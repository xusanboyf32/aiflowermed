"""Auth so'rov va javoblari shakli."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    # max_length — juda katta so'rovni Pydantic'ning o'zi rad etsin (hash'ga yetib kelmasin).
    # Aniq qoidalar (uzunlik, belgilar) service'da — tushunarli o'zbekcha xabar bilan.
    username: str = Field(max_length=100, examples=["ali_2026"])
    password: str = Field(max_length=1024, examples=["kuchli-parol-1"])


class LoginRequest(BaseModel):
    username: str = Field(max_length=100, examples=["ali_2026"])
    password: str = Field(max_length=1024, examples=["kuchli-parol-1"])


class ProfileUpdate(BaseModel):
    """
    PATCH: faqat YUBORILGAN maydonlar o'zgaradi. null yoki "" — maydonni tozalaydi.
        {"phone": "+998 90 123 45 67"}   → faqat telefon o'zgaradi, ism-familiya o'z holicha
    """
    first_name: str | None = Field(default=None, max_length=200, examples=["Rustam"])
    last_name: str | None = Field(default=None, max_length=200, examples=["Karimov"])
    phone: str | None = Field(default=None, max_length=40, examples=["+998 90 123 45 67"])


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class UserOut(BaseModel):
    """Foydalanuvchi haqida mijozga qaytariladigan ma'lumot. password_hash bu yerda YO'Q."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    first_name: str | None
    last_name: str | None
    phone: str | None
    created_at: datetime


class TokenResponse(BaseModel):
    """
    Access token — javob tanasida (frontend xotirada saqlaydi, localStorage'da EMAS).
    Refresh token — bu yerda YO'Q: u httpOnly cookie'da, JavaScript uni ko'ra olmaydi.
    """
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token necha soniya amal qiladi")
    user: UserOut
