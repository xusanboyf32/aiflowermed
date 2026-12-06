"""
Cursor bo'yicha sahifalash.

Nega ?page=2 emas:
    Foydalanuvchi 1-sahifani o'qiyotganda yangi xabar qo'shilsa, hamma narsa bittaga siljiydi —
    2-sahifada 1-sahifadagi oxirgi element QAYTA chiqadi (yoki bittasi tushib qoladi).
Cursor — "qaysi elementda to'xtadim" belgisi (vaqt + id). Keyingi sahifa "shundan keyingilar".
Ro'yxat o'zgarsa ham takror va yo'qotish bo'lmaydi. Telegram, ChatGPT, Slack — hammasi shunday.

Cursor mijoz uchun "qora quti": base64 satr, ichini bilishi va o'zgartirishi shart emas.
"""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import datetime

from app.core.errors import AppError


@dataclass(frozen=True)
class Cursor:
    at: datetime
    id: uuid.UUID


def encode_cursor(at: datetime, id_: uuid.UUID) -> str:
    raw = json.dumps({"t": at.isoformat(), "id": str(id_)}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(value: str | None) -> Cursor | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        data = json.loads(raw)
        return Cursor(at=datetime.fromisoformat(data["t"]), id=uuid.UUID(data["id"]))
    except (binascii.Error, ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise AppError(422, "invalid_cursor", "Sahifa belgisi (cursor) noto'g'ri.") from None
