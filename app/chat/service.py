"""
Suhbatlar: yaratish, ro'yxat, ko'rish, nomini o'zgartirish, o'chirish.

Hamma amal FAQAT egasi uchun. Begona yoki mavjud bo'lmagan suhbat — bir xil 404.
"""

from __future__ import annotations

import re
import uuid

from app.chat.pagination import decode_cursor, encode_cursor
from app.chat.schemas import ConversationDetail, ConversationOut, ConversationsPage, MessageOut, MessagesPage
from app.core.errors import AppError
from app.db.models import Conversation, User
from app.repositories.conversation_repo import ConversationRepository

TITLE_MAX = 120
DEFAULT_TITLE = "Yangi suhbat"


def not_found() -> AppError:
    # Har safar YANGI obyekt: bitta umumiy xatoni qayta-qayta raise qilsak, unga traceback'lar yopishib qoladi
    return AppError(404, "not_found", "Suhbat topilmadi.")


def clean_title(title: str | None, default: str | None = None) -> str:
    """"  Pomidor   barglari  " → "Pomidor barglari". Bo'sh → default yoki xato."""
    title = re.sub(r"\s+", " ", title or "").strip()
    if not title:
        if default is not None:
            return default
        raise AppError(422, "invalid_title", "Suhbat nomi bo'sh bo'lmasin.")
    if len(title) > TITLE_MAX:
        raise AppError(422, "invalid_title", f"Suhbat nomi {TITLE_MAX} belgidan oshmasin.")
    return title


class ChatService:
    async def create(self, repo: ConversationRepository, user: User, title: str | None) -> Conversation:
        return await repo.add(Conversation(user_id=user.id, title=clean_title(title, DEFAULT_TITLE)))

    async def list(self, repo: ConversationRepository, user: User, limit: int,
                   cursor: str | None) -> ConversationsPage:
        # limit + 1 ta olamiz: ortiqchasi bo'lsa — keyingi sahifa bor (alohida COUNT so'rovisiz)
        rows = await repo.list_for_user(user.id, limit + 1, decode_cursor(cursor))
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = encode_cursor(rows[-1].updated_at, rows[-1].id) if has_more else None
        return ConversationsPage(items=[ConversationOut.model_validate(c) for c in rows], next_cursor=next_cursor)

    async def get(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID) -> Conversation:
        conv = await repo.get_owned(conversation_id, user.id)
        if conv is None:
            raise not_found()
        return conv

    async def messages(self, repo: ConversationRepository, conv: Conversation, limit: int,
                       cursor: str | None) -> MessagesPage:
        rows = await repo.messages(conv.id, limit + 1, decode_cursor(cursor))
        has_more = len(rows) > limit
        rows = rows[-limit:] if has_more else rows        # eng eskisi — ortiqcha (keyingi sahifa belgisi)
        next_cursor = encode_cursor(rows[0].created_at, rows[0].id) if has_more else None
        return MessagesPage(items=[MessageOut.model_validate(m) for m in rows], next_cursor=next_cursor)

    async def detail(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID,
                     limit: int) -> ConversationDetail:
        conv = await self.get(repo, user, conversation_id)
        page = await self.messages(repo, conv, limit, None)
        return ConversationDetail(**ConversationOut.model_validate(conv).model_dump(), messages=page)

    async def rename(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID,
                     title: str) -> Conversation:
        conv = await self.get(repo, user, conversation_id)
        conv.title = clean_title(title)
        await repo.commit()
        return conv

    async def delete(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID) -> None:
        conv = await self.get(repo, user, conversation_id)
        await repo.delete(conv.id)
