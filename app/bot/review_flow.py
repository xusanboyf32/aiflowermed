"""
Agronom javobini qabul qilish mantig'i — Telegram'dan mustaqil (oson test qilinadi).

Bosqichlar:
    1. Agronom xabarga Reply qilib matn yozadi        → check_answer()
    2. Bot toifa tugmalarini ko'rsatadi, agronom bosadi → submit()
"""

from __future__ import annotations

import uuid
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.labels import REVIEW_LABELS
from app.repositories.diagnosis_repo import AlreadyReviewed, DiagnosisNotFound, DiagnosisRepository

MIN_ANSWER_LENGTH = 10


class SubmitResult(str, Enum):
    SAVED = "saved"
    NOT_FOUND = "not_found"
    ALREADY_REVIEWED = "already_reviewed"
    BAD_LABEL = "bad_label"
    TOO_SHORT = "too_short"


def check_answer(text: str | None) -> SubmitResult | None:
    """Matn yaroqli bo'lsa None, aks holda sabab."""
    if not text or len(text.strip()) < MIN_ANSWER_LENGTH:
        return SubmitResult.TOO_SHORT
    return None


class ReviewFlow:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def submit(self, diagnosis_id: uuid.UUID, answer: str, label: str) -> SubmitResult:
        if label not in REVIEW_LABELS:
            return SubmitResult.BAD_LABEL
        if check_answer(answer):
            return SubmitResult.TOO_SHORT
        async with self.session_factory() as session:
            try:
                await DiagnosisRepository(session).save_review(diagnosis_id, answer.strip(), label)
            except DiagnosisNotFound:
                return SubmitResult.NOT_FOUND
            except AlreadyReviewed:
                return SubmitResult.ALREADY_REVIEWED
        return SubmitResult.SAVED

    async def pending_count(self) -> int:
        async with self.session_factory() as session:
            return await DiagnosisRepository(session).count_pending()
