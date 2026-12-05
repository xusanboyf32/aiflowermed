"""Auth so'rov va javoblari shakli."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    # max_length — juda katta so'rovni Pydantic'ning o'zi rad etsin (hash'ga yetib kelmasin).
    # Aniq qoidalar (uzunlik, belgilar) service'da — tushunarli o'zbekcha xabar bilan.
    username: str = Field(max_length=100, examples=["ali_2026"])
    password: str = Field(max_length=1024, examples=["kuchli-parol-1"])


class UserOut(BaseModel):
    """Foydalanuvchi haqida mijozga qaytariladigan ma'lumot. password_hash bu yerda YO'Q."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    first_name: str | None
    last_name: str | None
    phone: str | None
    created_at: datetime
