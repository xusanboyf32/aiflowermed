"""
Urinishlarni cheklash (rate limiting / lockout).

Qoida (Rule): "oyna" (window) ichida `limit` ta hodisa bo'lsa — `lock` muddatiga qulf.
    login       — username + IP: 24 soatda 10 ta xato → 24 soat qulf
    login_ip    — faqat IP:      1 soatda 100 ta xato → 1 soat qulf
    register_ip — faqat IP:      1 soatda 10 ta yangi hisob → 1 soat qulf

Nega login qulfi username + IP bo'yicha (faqat username emas):
    Aks holda hujumchi ataylab "rustam" ga 10 ta xato yuborib, HAQIQIY Rustamni 24 soatga
    hisobidan chiqarib qo'yardi (lockout orqali DoS). Endi hujumchi faqat o'zini bloklaydi.
Nega IP qulfi yumshoq (1 soat, 100 ta):
    Mobil operatorlar ko'p foydalanuvchiga BITTA umumiy IP beradi (CGNAT). Qattiq IP qulfi
    yuzlab begunoh odamni ham bloklardi. Bu qoida faqat "bitta IP'dan ommaviy hujum"ga qarshi.

Qulf tugashi bilan hisob nolga tushadi. To'g'ri login — login hisobini darhol nolga tushiradi.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.repositories.throttle_repo import ThrottleRepository


@dataclass(frozen=True)
class Rule:
    name: str
    limit: int
    window: timedelta
    lock: timedelta

    def key(self, *parts: str) -> str:
        return f"{self.name}:" + "|".join(parts)


@dataclass(frozen=True)
class Locked:
    retry_after: int            # necha soniyadan keyin urinish mumkin


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class Throttler:
    def __init__(self, repo: ThrottleRepository):
        self.repo = repo

    async def locked(self, rule: Rule, key: str, now: datetime) -> Locked | None:
        """Qulf bormi? Bazaga faqat o'qish — yozish yo'q."""
        row = await self.repo.get(key)
        if row is not None and row.locked_until is not None and _utc(row.locked_until) > now:
            return Locked(retry_after=math.ceil((_utc(row.locked_until) - now).total_seconds()))
        return None

    async def hit(self, rule: Rule, key: str, now: datetime) -> tuple[int, Locked | None]:
        """
        Bitta hodisa (xato login, yangi hisob) qayd etiladi.
        Qaytaradi: (yana nechta urinish qoldi, qulf — agar aynan shu hodisa qulfga olib kelgan bo'lsa).
        """
        row = await self.repo.get_or_create_for_update(key, now)
        lock_over = row.locked_until is not None and _utc(row.locked_until) <= now
        if lock_over or now - _utc(row.window_started_at) > rule.window:
            row.count, row.window_started_at, row.locked_until = 0, now, None     # yangi oyna
        row.count += 1
        if row.count >= rule.limit:
            row.locked_until = now + rule.lock
            await self.repo.delete_stale(now - timedelta(days=7), now)
            return 0, Locked(retry_after=math.ceil(rule.lock.total_seconds()))
        return rule.limit - row.count, None

    async def reset(self, key: str) -> None:
        await self.repo.delete(key)


def retry_text(seconds: int) -> str:
    """3600 → "1 soat", 900 → "15 daqiqa", 86399 → "24 soat"."""
    if seconds >= 3600:
        return f"{math.ceil(seconds / 3600)} soat"
    return f"{max(1, math.ceil(seconds / 60))} daqiqa"
