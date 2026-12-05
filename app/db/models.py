"""
Ma'lumotlar bazasi jadvallari.

diagnoses          — har bir so'rov (1–5 rasm) = bitta tashxis
diagnosis_images   — tashxisdagi har bir rasm (faylning o'zi diskda/S3'da, bu yerda manzili)

Tashxisning hayot yo'li (status):
    diagnosed       — model ishonchli javob berdi, tamom
    pending_review  — model ikkilandi, agronom javobini kutyapti
    reviewed        — agronom javob berdi
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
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
    agronomist_answer: Mapped[str | None] = mapped_column(Text)        # foydalanuvchiga ko'rinadi
    agronomist_label: Mapped[str | None] = mapped_column(String(100))  # o'qitish uchun toifa
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Agronomga Telegram orqali yuborilgan vaqt. NULL = hali yuborilmagan.
    # Bot shu ustun bo'yicha "kimga hali xabar bormagan"ini topadi (outbox pattern).
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    images: Mapped[list[DiagnosisImage]] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan", order_by="DiagnosisImage.position",
        lazy="selectin",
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

    diagnosis: Mapped[Diagnosis] = relationship(back_populates="images")
