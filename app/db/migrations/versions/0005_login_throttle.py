"""login_throttle — urinishlar hisobi va qulflar (parolni terib topishga qarshi)

key — "login:<username>|ip:<ip>", "login_ip:<ip>" yoki "register_ip:<ip>".
window_started_at bo'yicha indeks — eskirgan qatorlarni tozalash uchun.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06 04:39:30.083931
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('login_throttle',
    sa.Column('key', sa.String(length=200), nullable=False),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('window_started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_login_throttle_window_started_at'), 'login_throttle', ['window_started_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_login_throttle_window_started_at'), table_name='login_throttle')
    op.drop_table('login_throttle')
