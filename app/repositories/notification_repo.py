"""Bildirishnomalar — faqat EGASI ko'radi va o'zgartiradi (begonasi — "topilmadi", IDOR yo'q)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Notification


class NotificationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_for_user(self, user_id: uuid.UUID, limit: int, unread_only: bool) -> list[Notification]:
        query = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            query = query.where(Notification.read_at.is_(None))
        query = query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
        return list((await self.session.execute(query)).scalars())

    async def unread_count(self, user_id: uuid.UUID) -> int:
        query = (select(func.count()).select_from(Notification)
                 .where(Notification.user_id == user_id, Notification.read_at.is_(None)))
        return (await self.session.execute(query)).scalar_one()

    async def mark_read(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Topilmasa (yoki begona bo'lsa) — False. Allaqachon o'qilgan bo'lsa — vaqti o'zgarmaydi."""
        n = (await self.session.execute(select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user_id))).scalar_one_or_none()
        if n is None:
            return False
        if n.read_at is None:
            n.read_at = datetime.now(timezone.utc)
            await self.session.commit()
        return True

    async def mark_all_read(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
            .values(read_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False))
        await self.session.commit()
