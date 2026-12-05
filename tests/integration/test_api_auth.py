"""Auth API: ro'yxatdan o'tish."""

import asyncio
import os

import pytest

pytest.importorskip("onnx")
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.auth.passwords import verify_password  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models import User  # noqa: E402
from app.db.session import make_engine, make_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers.tiny_model import make_model_dir  # noqa: E402

REGISTER = "/api/v1/auth/register"
GOOD = {"username": "ali_2026", "password": "kuchli-parol-1"}


def _run_on_db(url: str, fn) -> None:
    async def _go():
        engine = make_engine(url)
        async with engine.begin() as conn:
            await conn.run_sync(fn)
        await engine.dispose()
    asyncio.run(_go())


@pytest.fixture
def db_url(tmp_path):
    url = os.environ.get("AIFM_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    _run_on_db(url, lambda c: (Base.metadata.drop_all(c), Base.metadata.create_all(c)))
    yield url
    _run_on_db(url, Base.metadata.drop_all)


@pytest.fixture
def client(tmp_path, db_url):
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy"))
    settings = Settings(_env_file=None, model_passport=str(passport), database_url_override=db_url,
                        storage_dir=str(tmp_path / "storage"))
    with TestClient(create_app(settings)) as c:
        yield c


def users_in_db(client) -> list[User]:
    async def _get():
        async with client.app.state.session_factory() as s:
            return list((await s.execute(select(User))).scalars())
    return client.portal.call(_get)


def test_register(client):
    r = client.post(REGISTER, json=GOOD)

    assert r.status_code == 201
    body = r.json()
    assert body["username"] == "ali_2026"
    assert body["first_name"] is None and body["phone"] is None      # profil ixtiyoriy
    assert "password" not in body and "password_hash" not in body     # parol hech qachon qaytmaydi


def test_password_is_stored_as_hash(client):
    client.post(REGISTER, json=GOOD)
    [user] = users_in_db(client)
    assert user.password_hash != GOOD["password"]
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(user.password_hash, GOOD["password"])


def test_username_is_lowercased(client):
    assert client.post(REGISTER, json={**GOOD, "username": "  Ali_2026 "}).json()["username"] == "ali_2026"


def test_username_taken_ignores_case(client):
    client.post(REGISTER, json=GOOD)
    r = client.post(REGISTER, json={**GOOD, "username": "ALI_2026"})
    assert r.status_code == 409
    assert r.json()["code"] == "username_taken"
    assert len(users_in_db(client)) == 1


@pytest.mark.parametrize("payload,code", [
    ({**GOOD, "username": "al"}, "invalid_username"),
    ({**GOOD, "username": "ali-vali"}, "invalid_username"),
    ({**GOOD, "password": "qisqa1"}, "weak_password"),
    ({**GOOD, "password": "12345678901"}, "weak_password"),
    ({**GOOD, "password": "ali_2026_parol"}, "weak_password"),        # ichida username
])
def test_rules(client, payload, code):
    r = client.post(REGISTER, json=payload)
    assert r.status_code == 422
    assert r.json()["code"] == code
    assert r.json()["message"]                                        # o'zbekcha sabab
    assert users_in_db(client) == []


def test_huge_password_is_rejected_before_hashing(client):
    r = client.post(REGISTER, json={**GOOD, "password": "x" * 10_000})
    assert r.status_code == 422                                       # Pydantic'ning o'zi rad etadi


def test_error_in_cyrillic(client):
    r = client.post(REGISTER, json={**GOOD, "password": "qisqa1"}, params={"script": "cyrl"})
    assert r.json()["message"].startswith("Парол")


def test_same_username_at_the_same_time(db_url):
    """Ikki so'rov bir vaqtda: ikkalasi "bo'sh" ni ko'radi, lekin bazadagi UNIQUE bittasini o'tkazadi."""
    from app.auth.service import AuthError, AuthService
    from app.repositories.user_repo import UserRepository

    async def _go():
        engine = make_engine(db_url)
        factory = make_session_factory(engine)

        async def one():
            async with factory() as s:
                try:
                    await AuthService().register(UserRepository(s), "vali", "kuchli-parol-1")
                    return "ok"
                except AuthError as e:
                    return e.code
        results = await asyncio.gather(one(), one())
        await engine.dispose()
        return sorted(results)

    assert asyncio.run(_go()) == ["ok", "username_taken"]
