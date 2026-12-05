"""
Agronom javobini tekshirish va saqlash — Telegram'dan mustaqil (oson test qilinadi).

Bot (handlers.py) faqat tugma va xabarlar bilan ishlaydi. "Javob to'g'rimi, saqlash mumkinmi"
degan qarorlar shu yerda. Shu sababli botdagi xatolar ham, bu yerdagi qoidalar ham alohida tekshiriladi.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import DiagnosisStatusDB
from app.domain.labels import REVIEW_LABELS, UNKNOWN_DISEASE
from app.domain.review import NewDiseaseInput, ReviewInput
from app.repositories.diagnosis_repo import AlreadyReviewed, DiagnosisNotFound, DiagnosisRepository

MAX_NOTE_LENGTH = 500          # izoh qisqa bo'lsin: umumiy ma'lumotni kartochka beradi
MIN_NAME_LENGTH = 3
MIN_DESCRIPTION_LENGTH = 20
MIN_TREATMENT_LENGTH = 10


class SubmitResult(str, Enum):
    SAVED = "saved"
    NOT_FOUND = "not_found"
    ALREADY_REVIEWED = "already_reviewed"
    BAD_LABEL = "bad_label"
    WRONG_IMAGE_COUNT = "wrong_image_count"
    NOTE_TOO_LONG = "note_too_long"
    NEW_DISEASE_REQUIRED = "new_disease_required"
    NEW_DISEASE_INCOMPLETE = "new_disease_incomplete"


def validate(review: ReviewInput, image_count: int) -> SubmitResult | None:
    """Javob yaroqli bo'lsa None, aks holda sabab. Bazaga hech narsa yozilmaydi."""
    if len(review.image_labels) != image_count:
        return SubmitResult.WRONG_IMAGE_COUNT
    if any(label not in REVIEW_LABELS for label in review.image_labels):
        return SubmitResult.BAD_LABEL
    if review.note and len(review.note) > MAX_NOTE_LENGTH:
        return SubmitResult.NOTE_TOO_LONG
    if UNKNOWN_DISEASE in review.image_labels:
        if review.new_disease is None:
            return SubmitResult.NEW_DISEASE_REQUIRED
        if problem := check_new_disease(review.new_disease):
            return problem
    return None


def check_new_disease(nd: NewDiseaseInput) -> SubmitResult | None:
    if (len(nd.name.strip()) < MIN_NAME_LENGTH
            or len(nd.description.strip()) < MIN_DESCRIPTION_LENGTH
            or len(nd.treatment.strip()) < MIN_TREATMENT_LENGTH):
        return SubmitResult.NEW_DISEASE_INCOMPLETE
    return None


@dataclass(frozen=True)
class ReviewTarget:
    """Bot javobni boshlashi uchun kerak bo'lgan ma'lumot."""
    diagnosis_id: uuid.UUID
    model_labels: list[str]              # model har bir rasm uchun nima degan


class ReviewFlow:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def target(self, diagnosis_id: uuid.UUID) -> ReviewTarget | SubmitResult:
        """Tugma bosilganda: so'rov hali javob kutyaptimi? Ha bo'lsa — model taxminlari bilan."""
        async with self.session_factory() as session:
            try:
                d = await DiagnosisRepository(session).get(diagnosis_id)
            except DiagnosisNotFound:
                return SubmitResult.NOT_FOUND
        if d.status == DiagnosisStatusDB.REVIEWED.value:
            return SubmitResult.ALREADY_REVIEWED
        return ReviewTarget(d.id, [im.predicted_class for im in d.images])

    async def submit(self, diagnosis_id: uuid.UUID, review: ReviewInput) -> SubmitResult:
        async with self.session_factory() as session:
            repo = DiagnosisRepository(session)
            try:
                diagnosis = await repo.get(diagnosis_id)
                if problem := validate(review, len(diagnosis.images)):
                    return problem
                await repo.save_review(diagnosis_id, review)
            except DiagnosisNotFound:
                return SubmitResult.NOT_FOUND
            except AlreadyReviewed:
                return SubmitResult.ALREADY_REVIEWED
        return SubmitResult.SAVED

    async def pending_count(self) -> int:
        async with self.session_factory() as session:
            return await DiagnosisRepository(session).count_pending()
