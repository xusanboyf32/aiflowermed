"""
Tokenlar.

ACCESS token (JWT, 15 daqiqa) — har bir so'rov bilan yuboriladi: Authorization: Bearer <token>.
    Ichida: kim (sub = user id), qachon berilgan (iat), qachon tugaydi (exp).
    Server imzo (HS256 + maxfiy kalit) orqali tekshiradi — bazaga murojaat qilmasdan.
    Ichidagi ma'lumot SHIFRLANMAGAN (base64) — u yerga parol yoki maxfiy narsa yozilmaydi.
    Imzo esa soxtalashtirishdan himoya qiladi: bitta harf o'zgarsa — token yaroqsiz.

REFRESH token (3 kun) — oddiy tasodifiy satr, JWT emas. Faqat yangi access token olish uchun.
    Bazada uning sha256 hash'i saqlanadi — shuning uchun uni bekor qilish (logout) mumkin.
    JWT'ni esa muddati tugamaguncha bekor qilib bo'lmaydi — shu sababli access qisqa (15 daq).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from dataclasses import dataclass

import jwt

ALGORITHM = "HS256"
ISSUER = "aiflowermed"
MIN_SECRET_LENGTH = 32


class InvalidToken(Exception):
    pass


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    issued_at: int              # iat — unix soniya (JWT standarti butun soniya saqlaydi)


def create_access_token(user_id: uuid.UUID, secret: str, minutes: int,
                        now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",                       # refresh yoki boshqa token bilan adashtirmaslik uchun
        "iss": ISSUER,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> AccessClaims:
    """Token to'g'ri va muddati o'tmagan bo'lsa — kim va qachon berilgan. Aks holda InvalidToken."""
    try:
        payload = jwt.decode(
            token, secret,
            algorithms=[ALGORITHM],             # FAQAT HS256: "alg: none" hujumiga yo'l qo'ymaydi
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        if payload.get("type") != "access":
            raise InvalidToken("access token emas")
        return AccessClaims(user_id=uuid.UUID(payload["sub"]), issued_at=int(payload["iat"]))
    except (jwt.PyJWTError, ValueError) as e:
        raise InvalidToken(str(e)) from e


def new_refresh_token() -> tuple[str, str]:
    """(mijozga beriladigan token, bazaga yoziladigan hash). 32 bayt = 256 bit tasodif."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    """
    Refresh token uchun sha256 yetarli (argon2 shart emas): token tasodifiy va uzun,
    uni taxmin qilib bo'lmaydi. Sekin hash faqat odam o'ylab topgan PAROLLAR uchun kerak.
    """
    return hashlib.sha256(raw.encode()).hexdigest()
