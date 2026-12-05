"""Refresh tokenlar ombori."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, token: RefreshToken) -> None:
        """Commit qilinmaydi — login bitta tranzaksiyada (last_login_at + token) saqlanadi."""
        self.session.add(token)
