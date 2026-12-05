"""Agronom belgisi har bir rasm uchun, reviewed_by, disease_proposals

Eski javoblarda belgi butun tashxis uchun bitta edi. Ular yo'qolmasligi uchun
migratsiya o'sha belgini tashxisdagi har bir rasmga ko'chiradi (backfill).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05 17:58:26.738109
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('disease_proposals',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('diagnosis_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('treatment', sa.Text(), nullable=False),
    sa.Column('reported_by', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['diagnosis_id'], ['diagnoses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('diagnosis_id')
    )
    with op.batch_alter_table('disease_proposals', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_disease_proposals_created_at'), ['created_at'], unique=False)

    with op.batch_alter_table('diagnoses', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reviewed_by', sa.BigInteger(), nullable=True))

    with op.batch_alter_table('diagnosis_images', schema=None) as batch_op:
        batch_op.add_column(sa.Column('agronomist_label', sa.String(length=100), nullable=True))

    # Backfill: eski (butun tashxis uchun bitta) belgini har bir rasmga ko'chiramiz
    op.execute("""
        UPDATE diagnosis_images
        SET agronomist_label = (
            SELECT d.agronomist_label FROM diagnoses d WHERE d.id = diagnosis_images.diagnosis_id
        )
        WHERE agronomist_label IS NULL
          AND diagnosis_id IN (SELECT id FROM diagnoses WHERE agronomist_label IS NOT NULL)
    """)


def downgrade() -> None:
    with op.batch_alter_table('diagnosis_images', schema=None) as batch_op:
        batch_op.drop_column('agronomist_label')

    with op.batch_alter_table('diagnoses', schema=None) as batch_op:
        batch_op.drop_column('reviewed_by')

    with op.batch_alter_table('disease_proposals', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_disease_proposals_created_at'))

    op.drop_table('disease_proposals')
