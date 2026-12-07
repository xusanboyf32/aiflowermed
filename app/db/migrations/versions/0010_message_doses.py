"""messages.doses: javob ostida ko'rsatilgan rasmiy dozalar

Avval dozalar javob matni oxiriga yopishtirilardi. Endi ular alohida saqlanadi: frontend ularni
kartochka qilib chizadi, LLM esa tarixda raqamlarni ko'rmaydi (ko'chirib, buzib yozmaydi).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-07 16:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0010'
down_revision: str | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('messages', sa.Column('doses', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('messages', 'doses')
