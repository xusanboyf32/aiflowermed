"""
Umumiy test sozlamalari.

Baza testlari uchun:
    AIFM_TEST_DATABASE_URL o'rnatilgan bo'lsa — o'sha bazada (CI'da PostgreSQL, lokal Docker)
    aks holda — vaqtinchalik SQLite faylida (hech narsa o'rnatish shart emas)
"""

import os

import pytest
from sqlalchemy import text

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.session import make_engine, make_session_factory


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
