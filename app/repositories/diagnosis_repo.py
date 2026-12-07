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

from app.db.models import Diagnosis, DiagnosisImage, DiagnosisStatusDB, DiseaseProposal
from app.domain.review import ReviewInput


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

    async def get(self, diagnosis_id: uuid.UUID, *, for_update: bool = False) -> Diagnosis:
        """
        for_update=True — qatorni tranzaksiya tugaguncha QULFLAYDI (SELECT ... FOR UPDATE).
        Boshqa tranzaksiya shu qatorni qulflamoqchi bo'lsa, birinchisi commit qilguncha kutadi.
        populate_existing — sessiyada eski nusxa bo'lsa ham, bazadagi YANGI holat o'qiladi.
        """
        diagnosis = await self.session.get(Diagnosis, diagnosis_id, with_for_update=for_update,
                                           populate_existing=for_update)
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

    async def save_review(self, diagnosis_id: uuid.UUID, review: ReviewInput) -> Diagnosis:
        """
        Agronom javobini BITTA tranzaksiyada saqlaydi: rasmlar belgisi, umumiy xulosa,
        izoh va (bo'lsa) yangi kasallik. Yarmi saqlanib, yarmi qolib ketmaydi.

        Qulf: ikki agronom bir vaqtda javob bersa, ikkinchisi birinchisining commit'ini kutadi,
        keyin statusni "reviewed" ko'radi va AlreadyReviewed oladi. Qulfsiz ikkalasi ham
        "pending" ni ko'rib, ikkalasi ham yozardi — oxirgisi birinchisini o'chirib yuborardi.
        """
        diagnosis = await self.get(diagnosis_id, for_update=True)
        if diagnosis.status == DiagnosisStatusDB.REVIEWED.value:
            raise AlreadyReviewed(str(diagnosis_id))
        if len(review.image_labels) != len(diagnosis.images):
            raise ValueError(f"rasmlar soni {len(diagnosis.images)}, belgilar {len(review.image_labels)}")

        for image, label in zip(diagnosis.images, review.image_labels):
            image.agronomist_label = label
        diagnosis.agronomist_label = review.overall
        diagnosis.agronomist_answer = review.note
        diagnosis.reviewed_by = review.reviewer_id
        diagnosis.status = DiagnosisStatusDB.REVIEWED.value
        diagnosis.reviewed_at = datetime.now(timezone.utc)
        if review.new_disease:
            diagnosis.proposal = DiseaseProposal(
                name=review.new_disease.name, description=review.new_disease.description,
                treatment=review.new_disease.treatment, reported_by=review.reviewer_id,
            )
        # Rasm chatda yuborilgan bo'lsa — agronom javobi o'sha chatga + bildirishnoma (shu tranzaksiyada).
        # Import shu yerda: chat moduli tashxis modullariga tayanadi (aylanma import bo'lmasin)
        from app.chat.agronomist import post_review
        await self.session.flush()
        await post_review(self.session, diagnosis)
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
