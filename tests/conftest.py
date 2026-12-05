"""
Umumiy test sozlamalari.

Baza testlari uchun:
    AIFM_TEST_DATABASE_URL o'rnatilgan bo'lsa — o'sha bazada (CI'da PostgreSQL, lokal Docker)
    aks holda — vaqtinchalik SQLite faylida (hech narsa o'rnatish shart emas)
"""

import os

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.session import make_engine, make_session_factory


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    """
    Testlar dasturchining .env fayliga va AIFM_* o'zgaruvchilariga bog'liq bo'lmasin.
    Aks holda kimdir .env da chegarani o'zgartirsa, testlar "o'z-o'zidan" buziladi
    (CI'da .env yo'q — u yerda o'tadi, kompyuterda yiqiladi).
    """
    for key in list(os.environ):
        if key.startswith("AIFM_") and key != "AIFM_TEST_DATABASE_URL":
            monkeypatch.delenv(key)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    # Testlar jadvallarni create_all bilan yaratadi (alembic_version yo'q).
    # Migratsiya tekshiruvining o'zi test_schema_check.py da alohida sinovdan o'tadi.
    monkeypatch.setenv("AIFM_CHECK_MIGRATIONS", "false")
    monkeypatch.setenv("AIFM_JWT_SECRET", "test-secret-" + "x" * 40)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def database_url(tmp_path):
    return os.environ.get("AIFM_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


@pytest.fixture
async def engine(database_url):
    engine = make_engine(database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        if engine.dialect.name == "postgresql":
            await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    await engine.dispose()


@pytest.fixture
async def session(engine):
    async with make_session_factory(engine)() as s:
        yield s
