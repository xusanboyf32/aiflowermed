"""diagnoses va diagnosis_images jadvallari

Revision ID: 0001
Revises: -
Create Date: 2026-12-03 14:34:05.309796
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('diagnoses',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('model_name', sa.String(length=100), nullable=False),
    sa.Column('predicted_class', sa.String(length=100), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('top', sa.JSON(), nullable=False),
    sa.Column('review_reasons', sa.JSON(), nullable=False),
    sa.Column('agronomist_answer', sa.Text(), nullable=True),
    sa.Column('agronomist_label', sa.String(length=100), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('diagnoses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_diagnoses_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_diagnoses_status'), ['status'], unique=False)

    op.create_table('diagnosis_images',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('diagnosis_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('storage_path', sa.String(length=500), nullable=False),
    sa.Column('original_filename', sa.String(length=255), nullable=True),
    sa.Column('predicted_class', sa.String(length=100), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('quality', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['diagnosis_id'], ['diagnoses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('diagnosis_images', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_diagnosis_images_diagnosis_id'), ['diagnosis_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('diagnosis_images', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_diagnosis_images_diagnosis_id'))

    op.drop_table('diagnosis_images')
    with op.batch_alter_table('diagnoses', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_diagnoses_status'))
        batch_op.drop_index(batch_op.f('ix_diagnoses_created_at'))

    op.drop_table('diagnoses')
