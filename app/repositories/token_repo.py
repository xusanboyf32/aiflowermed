"""Refresh tokenlar ombori."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, token: RefreshToken) -> None:
        """Commit qilinmaydi — chaqirgan joy bitta tranzaksiyada saqlaydi."""
        self.session.add(token)

    async def get_for_update(self, token_hash: str) -> RefreshToken | None:
        """
        Qatorni QULFLAB o'qiydi: shu token bilan ishlayotgan boshqa so'rov tugaguncha kutadi.

        Nega kerak: refresh va logout bir vaqtda kelsa, qulfsiz logout zanjirni bekor qiladi,
        refresh esa shu payt yangi token yozib qo'yadi — chiqqan odamning sessiyasi tirik qoladi.
        (test_logout_during_refresh_leaves_no_live_session: qulfsiz — yiqiladi, qulf bilan — o'tadi.)
        """
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
            .with_for_update().execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def revoke_family(self, family_id: uuid.UUID, now: datetime) -> None:
        """Bitta logindan boshlangan butun zanjirni bekor qiladi (logout yoki o'g'irlik)."""
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    async def get(self, token_hash: str) -> RefreshToken | None:
        result = await self.session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        return result.scalar_one_or_none()

    async def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime,
                                  keep_family: uuid.UUID | None = None) -> None:
        """Foydalanuvchining HAMMA qurilmalaridagi sessiyalar (keep_family — joriy qurilmadan tashqari)."""
        query = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        if keep_family is not None:
            query = query.where(RefreshToken.family_id != keep_family)
        await self.session.execute(query.values(revoked_at=now))

    async def commit(self) -> None:
        await self.session.commit()
