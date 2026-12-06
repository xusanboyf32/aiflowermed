"""chat indekslariga id qo'shildi — sahifalashda alohida Sort bo'lmasin

Sahifalash ORDER BY (vaqt DESC, id DESC) bilan. Indeks (suhbat, vaqt) edi — PostgreSQL
qatorlarni indeksdan topib, keyin ALOHIDA saralardi (EXPLAIN'da "Sort"). Uzun suhbatda bu
har safar hamma xabarni o'qish degani. (suhbat, vaqt, id) indeksi tartibni o'zi beradi:
PostgreSQL faqat kerakli 30 tasini o'qiydi ("Index Scan Backward", Sort yo'q).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06 06:26:33.339764
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f('ix_conversations_user_updated'), table_name='conversations')
    op.create_index('ix_conversations_user_updated', 'conversations', ['user_id', 'updated_at', 'id'], unique=False)
    op.drop_index(op.f('ix_messages_conversation_created'), table_name='messages')
    op.create_index('ix_messages_conversation_created', 'messages', ['conversation_id', 'created_at', 'id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_messages_conversation_created', table_name='messages')
    op.create_index(op.f('ix_messages_conversation_created'), 'messages', ['conversation_id', 'created_at'], unique=False)
    op.drop_index('ix_conversations_user_updated', table_name='conversations')
    op.create_index(op.f('ix_conversations_user_updated'), 'conversations', ['user_id', 'updated_at'], unique=False)
