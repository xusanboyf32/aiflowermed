"""
Tashxislar ombori (Repository pattern).

Servis "bazaga qanday yoziladi"ni bilmaydi — faqat shu sinfning metodlarini chaqiradi.
Foydasi: SQL bitta joyda; testlarda bazani almashtirish oson; servis kodi toza.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Diagnosis, DiagnosisImage, DiagnosisStatusDB


class DiagnosisNotFound(Exception):
    pass


class AlreadyReviewed(Exception):
    pass


class DiagnosisRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, diagnosis: Diagnosis, images: list[DiagnosisImage]) -> Diagnosis:
        diagnosis.images = images
        self.session.add(diagnosis)
        await self.session.commit()
        return diagnosis

    async def get(self, diagnosis_id: uuid.UUID) -> Diagnosis:
        diagnosis = await self.session.get(Diagnosis, diagnosis_id)
        if diagnosis is None:
            raise DiagnosisNotFound(str(diagnosis_id))
        return diagnosis

    async def list_pending(self, limit: int = 50) -> list[Diagnosis]:
        """Agronom javobini kutayotganlar — eng eskisi birinchi."""
        result = await self.session.execute(
            select(Diagnosis)
            .where(Diagnosis.status == DiagnosisStatusDB.PENDING_REVIEW.value)
            .order_by(Diagnosis.created_at)
            .limit(limit)
        )
        return list(result.scalars())

    async def list_unnotified(self, limit: int = 20) -> list[Diagnosis]:
        """Agronom kutayotgan, lekin unga hali Telegram xabari bormaganlar."""
        result = await self.session.execute(
            select(Diagnosis)
            .where(Diagnosis.status == DiagnosisStatusDB.PENDING_REVIEW.value,
                   Diagnosis.notified_at.is_(None))
            .order_by(Diagnosis.created_at)
            .limit(limit)
        )
        return list(result.scalars())

    async def mark_notified(self, diagnosis_id: uuid.UUID) -> None:
        diagnosis = await self.get(diagnosis_id)
        diagnosis.notified_at = datetime.now(timezone.utc)
        await self.session.commit()

    async def count_pending(self) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(Diagnosis)
            .where(Diagnosis.status == DiagnosisStatusDB.PENDING_REVIEW.value)
        )
        return int(result.scalar_one())

    async def save_review(self, diagnosis_id: uuid.UUID, answer: str, label: str) -> Diagnosis:
        diagnosis = await self.get(diagnosis_id)
        if diagnosis.status == DiagnosisStatusDB.REVIEWED.value:
            raise AlreadyReviewed(str(diagnosis_id))
        diagnosis.agronomist_answer = answer
        diagnosis.agronomist_label = label
        diagnosis.status = DiagnosisStatusDB.REVIEWED.value
        diagnosis.reviewed_at = datetime.now(timezone.utc)
        await self.session.commit()
        return diagnosis

    async def list_reviewed(self) -> list[Diagnosis]:
        """O'qitish uchun eksport: agronom toifa belgilagan hamma tashxislar."""
        result = await self.session.execute(
            select(Diagnosis)
            .where(Diagnosis.status == DiagnosisStatusDB.REVIEWED.value)
            .order_by(Diagnosis.reviewed_at)
        )
        return list(result.scalars())
