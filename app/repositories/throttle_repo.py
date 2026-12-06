"""Urinishlar hisobi ombori (login_throttle jadvali)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LoginThrottle


class ThrottleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, key: str) -> LoginThrottle | None:
        return await self.session.get(LoginThrottle, key)

    async def get_or_create_for_update(self, key: str, now: datetime) -> LoginThrottle:
        """
        Qatorni QULFLAB oladi (yo'q bo'lsa yaratadi). Bir vaqtda 20 ta xato so'rov kelsa ham
        hisob to'g'ri oshadi: har biri navbat bilan o'qiydi va yozadi (yo'qolgan yangilanish bo'lmaydi).
        """
        for _ in range(2):
            row = (await self.session.execute(
                select(LoginThrottle).where(LoginThrottle.key == key)
                .with_for_update().execution_options(populate_existing=True)
            )).scalar_one_or_none()
            if row is not None:
                return row
            try:
                async with self.session.begin_nested():     # SAVEPOINT: ikki so'rov bir vaqtda yaratsa
                    row = LoginThrottle(key=key, count=0, window_started_at=now)
                    self.session.add(row)
                return row
            except IntegrityError:
                continue                                    # boshqasi yaratib ulgurdi — qayta o'qiymiz
        raise RuntimeError(f"throttle qatorini olib bo'lmadi: {key}")

    async def delete(self, key: str) -> None:
        await self.session.execute(delete(LoginThrottle).where(LoginThrottle.key == key))

    async def delete_stale(self, older_than: datetime, now: datetime) -> None:
        """Eskirgan qatorlar (oyna tugagan va qulf yo'q/tugagan) — jadval cheksiz o'smasin."""
        await self.session.execute(
            delete(LoginThrottle).where(
                LoginThrottle.window_started_at < older_than,
                or_(LoginThrottle.locked_until.is_(None), LoginThrottle.locked_until < now),
            )
            # Faqat bazada o'chiriladi: sessiyadagi obyektlarni Python'da qayta tekshirish shart emas
            # (o'chirilayotganlar — 7 kunlik eski qatorlar, hozir ishlatilayotgani emas)
            .execution_options(synchronize_session=False)
        )
