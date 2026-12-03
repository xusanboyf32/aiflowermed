"""Baza ulanishi: engine (ulanishlar hovuzi) va sessiya yaratuvchi."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def make_engine(url: str) -> AsyncEngine:
    # pool_pre_ping: ulanish uzilib qolgan bo'lsa (masalan, baza qayta ishga tushgan),
    # so'rovdan oldin tekshirib, yangisini oladi — "server closed the connection" xatosi o'rniga.
    return create_async_engine(url, pool_pre_ping=True)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: commit'dan keyin ham obyekt maydonlarini o'qish mumkin
    return async_sessionmaker(engine, expire_on_commit=False)


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session
