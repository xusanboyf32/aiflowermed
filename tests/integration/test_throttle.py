"""Urinishlarni cheklash: hisob, qulf, qulfning ochilishi (vaqt qo'lda boshqariladi)."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.auth.throttle import Rule, Throttler, retry_text
from app.db.models import LoginThrottle
from app.db.session import make_session_factory
from app.repositories.throttle_repo import ThrottleRepository

pytestmark = pytest.mark.anyio

RULE = Rule("login", limit=3, window=timedelta(hours=24), lock=timedelta(hours=24))
KEY = RULE.key("rustam", "ip:1.2.3.4")
T0 = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def throttler(session):
    return Throttler(ThrottleRepository(session))


async def hit(throttler, session, at):
    result = await throttler.hit(RULE, KEY, at)
    await session.commit()
    return result


async def test_counts_down_then_locks(throttler, session):
    assert await hit(throttler, session, T0) == (2, None)
    assert await hit(throttler, session, T0) == (1, None)
    left, locked = await hit(throttler, session, T0)
    assert left == 0 and locked.retry_after == 24 * 3600
    assert (await throttler.locked(RULE, KEY, T0 + timedelta(hours=1))).retry_after == 23 * 3600


async def test_lock_opens_by_itself_after_24_hours(throttler, session):
    for _ in range(3):
        await hit(throttler, session, T0)
    assert await throttler.locked(RULE, KEY, T0 + timedelta(hours=23, minutes=59)) is not None
    assert await throttler.locked(RULE, KEY, T0 + timedelta(hours=24, seconds=1)) is None
    # Qulf tugagach — hisob noldan: yana 3 ta urinish bor
    assert await hit(throttler, session, T0 + timedelta(hours=25)) == (2, None)


async def test_old_failures_are_forgotten(throttler, session):
    """Oyna (24 soat) o'tsa — eski xatolar hisobga kirmaydi."""
    await hit(throttler, session, T0)
    await hit(throttler, session, T0)
    assert await hit(throttler, session, T0 + timedelta(hours=25)) == (2, None)


async def test_reset(throttler, session):
    await hit(throttler, session, T0)
    await throttler.reset(KEY)
    await session.commit()
    assert await session.get(LoginThrottle, KEY) is None


async def test_keys_are_independent(throttler, session):
    for _ in range(3):
        await hit(throttler, session, T0)
    assert await throttler.locked(RULE, RULE.key("rustam", "ip:9.9.9.9"), T0) is None
    assert await throttler.locked(RULE, RULE.key("vali", "ip:1.2.3.4"), T0) is None


async def test_stale_rows_are_cleaned(throttler, session):
    session.add(LoginThrottle(key="login:eski|ip:x", count=1, window_started_at=T0 - timedelta(days=30)))
    await session.commit()
    for _ in range(3):                                   # qulf paytida tozalash ishga tushadi
        await hit(throttler, session, T0)
    assert await session.get(LoginThrottle, "login:eski|ip:x") is None
    assert await session.get(LoginThrottle, KEY) is not None


async def test_parallel_failures_are_all_counted(engine):
    """
    20 ta xato so'rov BIR VAQTDA. Qulfsiz: ikkitasi bir xil eski qiymatni o'qib, bittasi
    yo'qolardi ("lost update") — hujumchi limitdan ko'p urinib olardi.
    """
    if engine.dialect.name != "postgresql":
        pytest.skip("Qator qulfi (FOR UPDATE) faqat PostgreSQL'da tekshiriladi")
    factory = make_session_factory(engine)
    rule = Rule("login", limit=1000, window=timedelta(hours=1), lock=timedelta(hours=1))

    async def one():
        async with factory() as s:
            await Throttler(ThrottleRepository(s)).hit(rule, "k", datetime.now(timezone.utc))
            await s.commit()
    await asyncio.gather(*(one() for _ in range(20)))

    async with factory() as s:
        assert (await s.get(LoginThrottle, "k")).count == 20


@pytest.mark.parametrize("seconds,text", [(86400, "24 soat"), (3600, "1 soat"), (3601, "2 soat"),
                                          (900, "15 daqiqa"), (30, "1 daqiqa")])
async def test_retry_text(seconds, text):
    assert retry_text(seconds) == text
