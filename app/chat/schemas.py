"""Chat API so'rov va javoblari shakli."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.knowledge.cards import Dose


class ConversationCreate(BaseModel):
    # max_length — 1 MB "nom"ni Pydantic'ning o'zi rad etsin. Aniq qoida (1–120) — servisda.
    title: str | None = Field(default=None, max_length=1000, examples=["Pomidor barglari sarg'aydi"])


class ConversationRename(BaseModel):
    title: str = Field(max_length=1000, examples=["Fitoftorozga qarshi kurash"])


class MessageCreate(BaseModel):
    # max_length — juda katta so'rovni Pydantic'ning o'zi rad etsin. Aniq qoida (1–2000) — servisda.
    content: str = Field(max_length=10_000, examples=["Pomidor barglari sarg'ayib, qora dog'lar paydo bo'ldi"])


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    """Mijozga: kim, nima, qachon. Tokenlar va tezlik — ichki ma'lumot, bu yerda yo'q."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    status: str
    diagnosis_id: uuid.UUID | None
    doses: list[Dose] | None = Field(default=None, description="Rasmiy dozalar — javob ostida kartochka bo'lib")
    created_at: datetime


class ConversationsPage(BaseModel):
    items: list[ConversationOut]
    next_cursor: str | None = Field(description="Keyingi sahifa uchun. null — boshqa yo'q")


class MessagesPage(BaseModel):
    items: list[MessageOut] = Field(description="Xronologik tartibda: eskisi tepada")
    next_cursor: str | None = Field(description="ESKIROQ xabarlar uchun. null — suhbat boshi")


class ConversationDetail(ConversationOut):
    """Suhbat + eng oxirgi xabarlar (chat oynasi ochilganda)."""
    messages: MessagesPage
