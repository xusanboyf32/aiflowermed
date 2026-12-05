"""users va refresh_tokens jadvallari: bazaning o'zi qo'riqlaydigan qoidalar."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import RefreshToken, User

pytestmark = pytest.mark.anyio


def user(username="ali") -> User:
    return User(username=username, password_hash="argon2-hash")


def token(user_id, token_hash="a" * 64) -> RefreshToken:
    return RefreshToken(user_id=user_id, token_hash=token_hash, family_id=uuid.uuid4(),
                        expires_at=datetime.now(timezone.utc) + timedelta(days=3))


async def test_user_defaults(session):
    u = user()
    session.add(u)
    await session.commit()
    assert u.is_active is True
    assert u.created_at is not None
    assert u.first_name is None and u.phone is None          # profil ixtiyoriy


async def test_username_is_unique(session):
    session.add(user("ali"))
    await session.commit()
    session.add(user("ali"))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_token_hash_is_unique(session):
    u = user()
    session.add(u)
    await session.commit()
    session.add_all([token(u.id, "b" * 64), token(u.id, "b" * 64)])
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_token_needs_existing_user(session, engine):
    if engine.dialect.name != "postgresql":
        pytest.skip("SQLite tashqi kalitlarni (foreign key) sukut bo'yicha tekshirmaydi")
    session.add(token(uuid.uuid4()))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_deleting_user_deletes_tokens(session, engine):
    if engine.dialect.name != "postgresql":
        pytest.skip("ON DELETE CASCADE — SQLite'da sukut bo'yicha o'chiq")
    u = user()
    session.add(u)
    await session.commit()
    session.add(token(u.id))
    await session.commit()

    await session.delete(u)
    await session.commit()
    assert (await session.execute(select(RefreshToken))).scalars().all() == []
