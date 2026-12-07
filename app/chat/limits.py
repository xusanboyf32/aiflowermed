"""
Kunlik savol limiti (Groq limiti yoki pullik API puli bitta odam tomonidan tugatib yuborilmasin).

Nima sanaladi: AI'ga ketgan har bir savol (matn ham, rasm ham) — ya'ni bugungi assistant javoblari.
    sanaladi:     tayyor javob; hozir yozilayotgani; mijoz o'zi chiqib ketgani (API puli baribir ketgan)
    sanalmaydi:   BIZNING tomondagi xato (Groq ishlamadi va h.k.) — foydalanuvchi aybsiz limit yo'qotmasin

Kun — Toshkent vaqti bilan 00:00 dan 00:00 gacha. O'zbekistonda yozgi vaqt yo'q, shuning uchun doimiy +05:00
(zoneinfo Windows'da qo'shimcha "tzdata" paketisiz ishlamaydi — keraksiz bog'liqlik).

Ikki so'rov bir vaqtda kelsa, limitdan 1–2 ta oshib ketishi mumkin (qulf qo'yilmagan) — bu yumshoq limit,
maqsad suiiste'molni to'xtatish, aniq hisob-kitob emas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

TASHKENT = timezone(timedelta(hours=5), "Asia/Tashkent")


def day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Shu payt tushgan Toshkent kunining boshlanishi va tugashi (UTC'da)."""
    local = now.astimezone(TASHKENT)
    start = datetime.combine(local.date(), time.min, tzinfo=TASHKENT)
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


@dataclass(frozen=True)
class Usage:
    limit: int
    used: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit

    def retry_after(self, now: datetime) -> int:
        return max(int((self.resets_at - now).total_seconds()), 1)


def limit_message(limit: int) -> str:
    return f"Bugungi {limit} ta savol tugadi. Ertaga soat 00:00 dan keyin yana yozishingiz mumkin."
