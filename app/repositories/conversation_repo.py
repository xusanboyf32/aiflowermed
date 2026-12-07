"""Suhbatlar va xabarlar ombori. Har bir so'rov EGASI bo'yicha cheklangan (user_id)."""

from __future__ import annotations

import uuid

from datetime import datetime

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.pagination import Cursor
from app.db.models import Conversation, Message, MessageRole, MessageStatus


CLIENT_DISCONNECTED = "client_disconnected"    # mijoz o'zi chiqib ketdi — javob uchun pul ketgan


class ConversationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, conv: Conversation) -> Conversation:
        self.session.add(conv)
        await self.session.commit()
        return conv

    async def get_owned(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation | None:
        """
        Faqat EGASI uchun. Begona suhbat ham, mavjud bo'lmagani ham — None (ikkalasi bir xil ko'rinadi).
        Shuning uchun "bunday suhbat bor, lekin sizniki emas" degan ma'lumot sizib chiqmaydi (IDOR).
        """
        result = await self.session.execute(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID, limit: int, after: Cursor | None) -> list[Conversation]:
        """Oxirgi yozilgani birinchi. after — oldingi sahifaning oxirgi elementi."""
        query = select(Conversation).where(Conversation.user_id == user_id)
        if after:
            # (updated_at, id) bo'yicha "undan kichiklar". id — bir xil vaqtdagi elementlarni ajratish uchun
            query = query.where(or_(Conversation.updated_at < after.at,
                                    and_(Conversation.updated_at == after.at, Conversation.id < after.id)))
        query = query.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(limit)
        return list((await self.session.execute(query)).scalars())

    async def messages(self, conversation_id: uuid.UUID, limit: int, before: Cursor | None) -> list[Message]:
        """
        Chat oynasi oxiridan ochiladi: avval ENG YANGI xabarlar, yuqoriga surilganda — eskilari.
        Bazadan teskari tartibda olinadi, javobda esa xronologik (eskisi tepada) qaytariladi.
        """
        query = select(Message).where(Message.conversation_id == conversation_id)
        if before:
            query = query.where(or_(Message.created_at < before.at,
                                    and_(Message.created_at == before.at, Message.id < before.id)))
        query = query.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
        return list(reversed(list((await self.session.execute(query)).scalars())))

    async def delete(self, conversation_id: uuid.UUID) -> None:
        """Bazadan butunlay. Xabarlarni baza o'zi o'chiradi (ON DELETE CASCADE)."""
        await self.session.execute(delete(Conversation).where(Conversation.id == conversation_id))
        await self.session.commit()

    async def commit(self) -> None:
        await self.session.commit()

    async def count_answers(self, user_id: uuid.UUID, start: datetime, end: datetime) -> int:
        """
        [start, end) oralig'ida shu foydalanuvchiga yozilgan AI javoblari soni (kunlik limit uchun).
        Bizning tomondagi xato bilan tugaganlar sanalmaydi; mijoz o'zi chiqib ketgani — sanaladi.
        """
        query = (
            select(func.count(Message.id))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.user_id == user_id,
                   Message.role == MessageRole.ASSISTANT.value,
                   Message.created_at >= start, Message.created_at < end,
                   or_(Message.status != MessageStatus.FAILED.value,
                       Message.error_code == CLIENT_DISCONNECTED)))
        return (await self.session.execute(query)).scalar_one()

