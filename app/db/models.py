"""
Ma'lumotlar bazasi jadvallari.

diagnoses          — har bir so'rov (1–5 rasm) = bitta tashxis
diagnosis_images   — tashxisdagi har bir rasm (faylning o'zi diskda/S3'da, bu yerda manzili)
disease_proposals  — agronom "🆕 Yangi kasallik" deb yozgan ma'lumot (keyin kartochkaga aylanadi)
users              — sayt foydalanuvchilari (tashxis uchun shart emas, chat uchun kerak)
refresh_tokens     — "eslab qolish" tokenlari: qaysi qurilmada kim kirgan, qachongacha
login_throttle     — urinishlar hisobi va qulflar (parolni terib topishga qarshi)
conversations      — chat suhbatlari (ChatGPT'dagi chap paneldagi har bir qator)
messages           — suhbatdagi xabarlar: foydalanuvchi, LLM javobi, agronom javobi

Tashxisning hayot yo'li (status):
    diagnosed       — model ishonchli javob berdi, tamom
    pending_review  — model ikkilandi, agronom javobini kutyapti
    reviewed        — agronom javob berdi
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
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


# ───────────────────────── foydalanuvchilar ─────────────────────────

class User(Base):
    """
    Sayt foydalanuvchisi. Tashxis qo'yish uchun kirish shart emas — bu jadval chat uchun.
    Tashxislar foydalanuvchiga bog'lanmaydi.
    """
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Doim kichik harfda saqlanadi: "Ali" va "ali" — bitta foydalanuvchi bo'lishi uchun
    username: Mapped[str] = mapped_column(String(32), unique=True)
    # Parolning o'zi EMAS — argon2 hash. Baza o'g'irlansa ham parolni bilib bo'lmaydi.
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)    # False — bloklangan

    # Profil — ixtiyoriy
    first_name: Mapped[str | None] = mapped_column(String(50))
    last_name: Mapped[str | None] = mapped_column(String(50))
    phone: Mapped[str | None] = mapped_column(String(13))             # +998XXXXXXXXX

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Parol o'zgargan vaqt. Bundan OLDIN berilgan access tokenlar yaroqsiz (o'g'irlangan bo'lsa ham)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    """
    Refresh token — foydalanuvchini 3 kun "eslab qoladi".

    Bazada tokenning o'zi emas, uning sha256 hash'i saqlanadi: baza o'g'irlansa ham
    undan kirib bo'lmaydi (parol kabi).

    Aylantirish (rotation): har yangilanishda eski token "ishlatilgan" (used_at) bo'ladi va
    o'sha oilaga (family_id) yangisi beriladi. Kimdir ISHLATILGAN tokenni qayta yuborsa —
    demak token o'g'irlangan: butun oila bekor qilinadi (revoked_at), hamma qayta kiradi.
    """
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 → 64 ta hex belgi
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)    # bitta logindan boshlangan zanjir
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))     # yangisiga almashtirilgan
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # logout yoki o'g'irlik


class LoginThrottle(Base):
    """
    Urinishlar hisobi. Bitta qator = bitta "kalit", masalan:
        login:rustam|ip:213.230.86.251   — shu IP'dan shu hisobga xato urinishlar
        login_ip:213.230.86.251          — shu IP'dan umuman xato urinishlar
        register_ip:213.230.86.251       — shu IP'dan ochilgan hisoblar

    Nega bazada (xotirada emas): serverda bir nechta jarayon (worker) ishlaydi —
    xotiradagi hisob har birida alohida bo'lardi va cheklovni aylanib o'tish oson bo'lardi.
    """
    __tablename__ = "login_throttle"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ───────────────────────── chat ─────────────────────────

class MessageRole(str, Enum):
    USER = "user"                  # foydalanuvchi savoli (matn yoki rasm)
    ASSISTANT = "assistant"        # LLM javobi yoki model tashxisi
    AGRONOMIST = "agronomist"      # agronomning Telegram'dan kelgan javobi


class MessageStatus(str, Enum):
    COMPLETE = "complete"
    STREAMING = "streaming"        # LLM javobni hali yozyapti
    FAILED = "failed"              # provayder ishlamadi, limit tugadi va h.k.


def _values(enum: type[Enum]) -> str:
    return ", ".join(f"'{e.value}'" for e in enum)


class Conversation(Base):
    """Suhbat. O'chirilsa — bazadan BUTUNLAY o'chadi (xabarlari bilan birga, ON DELETE CASCADE)."""
    __tablename__ = "conversations"
    __table_args__ = (
        # "Mening suhbatlarim" ro'yxati: shu foydalanuvchiniki, oxirgi yozilgani birinchi.
        # id ham indeksda — ORDER BY updated_at, id ni indeksning o'zi beradi (alohida Sort yo'q)
        Index("ix_conversations_user_updated", "user_id", "updated_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)  # oxirgi xabar vaqti


class Message(Base):
    """
    Suhbatdagi bitta xabar.

    Tarix (messages) suhbat obyekti bilan AVTOMATIK yuklanmaydi (relationship yo'q):
    uzun suhbatda minglab xabar bo'lishi mumkin — har doim aniq so'rov bilan, sahifalab o'qiladi.
    """
    __tablename__ = "messages"
    __table_args__ = (
        # Tarix aynan shu tartibda o'qiladi: suhbat bo'yicha, vaqt bo'yicha (+ id — sahifalash uchun)
        Index("ix_messages_conversation_created", "conversation_id", "created_at", "id"),
        # Baza darajasida qo'riqchi: kodda xato bo'lsa ham noto'g'ri qiymat yozilmaydi
        CheckConstraint(f"role IN ({_values(MessageRole)})", name="ck_messages_role"),
        CheckConstraint(f"status IN ({_values(MessageStatus)})", name="ck_messages_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default=MessageStatus.COMPLETE.value)
    # Rasm yuborilgan bo'lsa — tashxisga havola (agronom javobi shu orqali shu chatga topib keladi).
    # Tashxis o'chirilsa xabar qoladi, havola bo'shaydi (SET NULL).
    diagnosis_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("diagnoses.id", ondelete="SET NULL"),
                                                           index=True)

    # LLM javobi haqida — xarajat, tezlik va modellarni solishtirish uchun
    provider: Mapped[str | None] = mapped_column(String(30))           # gemini / groq
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(50))        # failed bo'lsa: nima uchun
    # Javob ostida ko'rsatilgan rasmiy dozalar (kartochkadan nusxa): mijozga aynan nima ko'rsatilgani saqlanadi
    doses: Mapped[list | None] = mapped_column(JSON)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ───────────────────────── bildirishnomalar ─────────────────────────

class NotificationKind(str, Enum):
    AGRONOMIST_REPLY = "agronomist_reply"      # agronom chatdagi rasmga javob berdi


class Notification(Base):
    """
    Foydalanuvchiga bildirishnoma ("Agronom javob berdi"). Frontend ularni so'rab turadi (polling),
    ustiga bosilganda — conversation_id/message_id bo'yicha o'sha chatdagi xabarga o'tadi.
    read_at NULL — hali o'qilmagan.
    """
    __tablename__ = "notifications"
    __table_args__ = (
        # "Mening bildirishnomalarim" — eng yangisi birinchi
        Index("ix_notifications_user_created", "user_id", "created_at", "id"),
        CheckConstraint(f"kind IN ({_values(NotificationKind)})", name="ck_notifications_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(String(200))
    # Suhbat yoki xabar o'chirilsa — bildirishnoma ham o'chadi (bosilsa bo'sh joyga olib bormasin)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"),
                                                       index=True)
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
