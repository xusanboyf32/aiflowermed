"""
Agronomga xabar yuboruvchi — OUTBOX pattern.

Oddiy yo'l: API tashxisni saqlagan zahoti Telegram'ga yuborsa bo'lardi. Lekin:
    - Telegram o'sha paytda ishlamasa → xabar yo'qoladi
    - Telegram sekin javob bersa → foydalanuvchi saytda kutib qoladi
Outbox yo'li: API faqat bazaga yozadi (status=pending_review, notified_at=NULL).
Bot har N soniyada bazani tekshiradi va yuborilmaganlarni yuboradi.
Telegram ishlamasa — notified_at NULL bo'lib qoladi va keyingi aylanishda qayta uriniladi.
Hech bir so'rov yo'qolmaydi.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Diagnosis
from app.repositories.diagnosis_repo import DiagnosisRepository
from app.storage.local import LocalImageStorage

log = logging.getLogger("bot.notifier")


class ReviewSender(Protocol):
    """Xabarni qanday yuborish — Telegram yoki testdagi soxta yuboruvchi."""

    async def send_review_request(self, chat_id: int, diagnosis: Diagnosis,
                                  images: list[bytes]) -> None: ...


class ReviewNotifier:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], sender: ReviewSender,
                 storage: LocalImageStorage, agronomist_ids: set[int]):
        self.session_factory = session_factory
        self.sender = sender
        self.storage = storage
        self.agronomist_ids = agronomist_ids

    async def run_once(self) -> int:
        """Bitta aylanish: yuborilmaganlarni yuboradi. Nechta yuborilganini qaytaradi."""
        sent = 0
        async with self.session_factory() as session:
            repo = DiagnosisRepository(session)
            for d in await repo.list_unnotified():
                try:
                    images = [self.storage.read(im.storage_path) for im in d.images]
                    for chat_id in self.agronomist_ids:
                        await self.sender.send_review_request(chat_id, d, images)
                except Exception:
                    # Belgilamaymiz → keyingi aylanishda qayta uriniladi
                    log.exception("yuborib bo'lmadi: %s", d.id)
                    continue
                await repo.mark_notified(d.id)
                sent += 1
                log.info("agronomga yuborildi: %s", d.id)
        return sent

    async def run_forever(self, interval: float) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:
                log.exception("notifier aylanishida xato")      # bot to'xtab qolmasligi uchun
            await asyncio.sleep(interval)
