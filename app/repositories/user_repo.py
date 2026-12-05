"""Foydalanuvchilar ombori — users jadvali bilan ishlash faqat shu yerda."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User


class UsernameTaken(Exception):
    pass


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_username(self, username: str) -> User | None:
        result = await self.session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def add(self, user: User) -> User:
        """
        Ikki kishi bir vaqtda bir xil username bilan ro'yxatdan o'tsa, ikkalasi ham
        "bo'sh" deb tekshiruvdan o'tishi mumkin. Oxirgi qo'riqchi — bazadagi UNIQUE:
        ikkinchisi IntegrityError oladi, biz uni tushunarli xatoga aylantiramiz.
        """
        self.session.add(user)
        try:
            await self.session.commit()
        except IntegrityError as e:
            await self.session.rollback()
            raise UsernameTaken(user.username) from e
        return user

    async def commit(self) -> None:
        await self.session.commit()
