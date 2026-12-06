"""users.password_changed_at — parol o'zgargan vaqt

Parol o'zgarganda shu vaqtdan OLDIN berilgan access tokenlar yaroqsiz bo'ladi.
Aks holda hujumchi qo'lidagi access token yana 15 daqiqagacha ishlab turardi
(JWT bazaga qaramasdan tekshiriladi — uni "bekor qilish"ning yagona yo'li shu).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06 05:22:24.538405
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('password_changed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # batch — SQLite ustunni o'chirishni to'g'ridan-to'g'ri bilmaydi (jadvalni qayta quradi)
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('password_changed_at')
