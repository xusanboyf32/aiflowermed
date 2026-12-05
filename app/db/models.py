"""
Ma'lumotlar bazasi jadvallari.

diagnoses          — har bir so'rov (1–5 rasm) = bitta tashxis
diagnosis_images   — tashxisdagi har bir rasm (faylning o'zi diskda/S3'da, bu yerda manzili)
disease_proposals  — agronom "🆕 Yangi kasallik" deb yozgan ma'lumot (keyin kartochkaga aylanadi)

Tashxisning hayot yo'li (status):
    diagnosed       — model ishonchli javob berdi, tamom
    pending_review  — model ikkilandi, agronom javobini kutyapti
    reviewed        — agronom javob berdi
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DiagnosisStatusDB(str, Enum):
    DIAGNOSED = "diagnosed"
    PENDING_REVIEW = "pending_review"
    REVIEWED = "reviewed"


class Diagnosis(Base):
    __tablename__ = "diagnoses"

    # UUID: tartib raqami (1, 2, 3...) emas — tasodifiy. Shuning uchun havolani
    # taxmin qilib, boshqa odamning natijasini ochib bo'lmaydi ("maxfiy havola").
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)

    # Model nima dedi — keyin "model qayerda adashgan?" tahlili uchun
    model_name: Mapped[str] = mapped_column(String(100))
    predicted_class: Mapped[str] = mapped_column(String(100))
    confidence: Mapped[float] = mapped_column(Float)
    top: Mapped[list] = mapped_column(JSON)                  # [{"disease_id":..,"probability":..}, ...]
    review_reasons: Mapped[list] = mapped_column(JSON, default=list)

    # Agronom javobi
    agronomist_answer: Mapped[str | None] = mapped_column(Text)        # qisqa izoh (ixtiyoriy)
    agronomist_label: Mapped[str | None] = mapped_column(String(100))  # umumiy xulosa (eng xavflisi)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger)       # agronomning Telegram ID'si

    # Agronomga Telegram orqali yuborilgan vaqt. NULL = hali yuborilmagan.
    # Bot shu ustun bo'yicha "kimga hali xabar bormagan"ini topadi (outbox pattern).
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    images: Mapped[list[DiagnosisImage]] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan", order_by="DiagnosisImage.position",
        lazy="selectin",
    )
    proposal: Mapped[DiseaseProposal | None] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan", uselist=False, lazy="selectin",
    )


class DiagnosisImage(Base):
    __tablename__ = "diagnosis_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    diagnosis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("diagnoses.id", ondelete="CASCADE"),
                                                   index=True)
    position: Mapped[int] = mapped_column(Integer)               # 0, 1, 2 ... — yuklangan tartib
    storage_path: Mapped[str] = mapped_column(String(500))       # rasm fayli qayerda
    original_filename: Mapped[str | None] = mapped_column(String(255))
    predicted_class: Mapped[str] = mapped_column(String(100))    # shu rasm uchun model javobi
    confidence: Mapped[float] = mapped_column(Float)
    quality: Mapped[dict] = mapped_column(JSON, default=dict)    # xiralik, yorug'lik... o'lchovlari
    # Agronom shu rasm uchun qo'ygan belgi — model v2 ni o'qitish uchun "to'g'ri javob"
    agronomist_label: Mapped[str | None] = mapped_column(String(100))

    diagnosis: Mapped[Diagnosis] = relationship(back_populates="images")


class DiseaseProposal(Base):
    """
    Ro'yxatda yo'q kasallik. Agronom botda nomi, tarifi va davolash usulini yozadi —
    mijoz shu matnni ko'radi. Keyin siz uni to'liq kartochkaga (knowledge/diseases/*.yaml) aylantirasiz.
    """
    __tablename__ = "disease_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    diagnosis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("diagnoses.id", ondelete="CASCADE"),
                                                   unique=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    treatment: Mapped[str] = mapped_column(Text)
    reported_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    diagnosis: Mapped[Diagnosis] = relationship(back_populates="proposal")
