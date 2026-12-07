"""Kunlik limit: Toshkent kuni chegaralari (UTC'da) va qolgan vaqt."""

from datetime import datetime, timezone

from app.chat.limits import Usage, day_bounds


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def test_day_starts_at_tashkent_midnight():
    # 2026-12-07 12:00 UTC = Toshkentda 17:00 → kun: 6-dekabr 19:00 UTC dan 7-dekabr 19:00 UTC gacha
    assert day_bounds(utc(2026, 12, 7, 12, 0)) == (utc(2026, 12, 6, 19, 0), utc(2026, 12, 7, 19, 0))


def test_new_day_begins_at_19_utc():
    assert day_bounds(utc(2026, 12, 7, 18, 59, 59))[1] == utc(2026, 12, 7, 19, 0)   # Toshkentda 23:59:59
    assert day_bounds(utc(2026, 12, 7, 19, 0))[0] == utc(2026, 12, 7, 19, 0)        # Toshkentda 00:00 — yangi kun


def test_usage_numbers():
    u = Usage(limit=30, used=31, resets_at=utc(2026, 12, 7, 19, 0))
    assert u.remaining == 0 and u.exhausted
    assert u.retry_after(utc(2026, 12, 7, 18, 0)) == 3600
    assert Usage(limit=30, used=12, resets_at=utc(2026, 12, 7, 19)).remaining == 18
