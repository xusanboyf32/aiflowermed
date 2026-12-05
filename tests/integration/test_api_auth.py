"""Auth API: ro'yxatdan o'tish, login, /me."""

import asyncio
import os

import pytest

pytest.importorskip("onnx")
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.auth.passwords import verify_password  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.auth.tokens import create_access_token, hash_refresh_token  # noqa: E402
from app.db.models import RefreshToken, User  # noqa: E402
from app.db.session import make_engine, make_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers.tiny_model import make_model_dir  # noqa: E402

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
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


def rows(client, model) -> list:
    async def _get():
        async with client.app.state.session_factory() as s:
            return list((await s.execute(select(model))).scalars())
    return client.portal.call(_get)


def users_in_db(client) -> list[User]:
    return rows(client, User)


def set_active(client, username: str, active: bool) -> None:
    async def _set():
        async with client.app.state.session_factory() as s:
            user = (await s.execute(select(User).where(User.username == username))).scalar_one()
            user.is_active = active
            await s.commit()
    client.portal.call(_set)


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
                    await AuthService("s" * 48).register(UserRepository(s), "vali", "kuchli-parol-1")
                    return "ok"
                except AuthError as e:
                    return e.code
        results = await asyncio.gather(one(), one())
        await engine.dispose()
        return sorted(results)

    assert asyncio.run(_go()) == ["ok", "username_taken"]


# ───────────────────────── login ─────────────────────────

@pytest.fixture
def registered(client):
    assert client.post(REGISTER, json=GOOD).status_code == 201
    return client


def test_login(registered):
    r = registered.post(LOGIN, json=GOOD)

    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["user"]["username"] == "ali_2026"
    assert "refresh" not in str(body).lower()                         # refresh — faqat cookie'da


def test_login_sets_safe_refresh_cookie(registered):
    r = registered.post(LOGIN, json=GOOD)
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("aifm_refresh=")
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie
    assert "max-age=259200" in cookie                                  # 3 kun


def test_refresh_token_is_stored_as_hash(registered):
    r = registered.post(LOGIN, json=GOOD)
    raw = r.cookies["aifm_refresh"]
    [token] = rows(registered, RefreshToken)
    assert token.token_hash == hash_refresh_token(raw)
    assert raw not in token.token_hash
    assert token.used_at is None and token.revoked_at is None


def test_login_updates_last_login(registered):
    assert users_in_db(registered)[0].last_login_at is None
    registered.post(LOGIN, json=GOOD)
    assert users_in_db(registered)[0].last_login_at is not None


def test_login_username_ignores_case(registered):
    assert registered.post(LOGIN, json={**GOOD, "username": " ALI_2026 "}).status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(registered):
    """Qaysi biri xato ekanini aytmaymiz — aks holda username'larni terib chiqish mumkin."""
    wrong = registered.post(LOGIN, json={**GOOD, "password": "boshqa-parol-1"})
    unknown = registered.post(LOGIN, json={**GOOD, "username": "yoq_odam"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.headers["www-authenticate"] == "Bearer"
    assert rows(registered, RefreshToken) == []                        # token berilmadi


def test_blocked_user_cannot_login(registered):
    set_active(registered, "ali_2026", False)
    r = registered.post(LOGIN, json=GOOD)
    assert r.status_code == 403
    assert r.json()["code"] == "user_blocked"


# ───────────────────────── /me ─────────────────────────

def token_of(client) -> str:
    return client.post(LOGIN, json=GOOD).json()["access_token"]


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_me(registered):
    r = registered.get(ME, headers=bearer(token_of(registered)))
    assert r.status_code == 200
    assert r.json()["username"] == "ali_2026"


def test_me_without_token(client):
    r = client.get(ME)
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("token", ["abc", "a.b.c", "Bearer"])
def test_me_with_garbage_token(client, token):
    r = client.get(ME, headers=bearer(token))
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_me_with_expired_token(registered):
    from datetime import datetime, timedelta, timezone
    user_id = users_in_db(registered)[0].id
    old = datetime.now(timezone.utc) - timedelta(minutes=16)
    expired = create_access_token(user_id, registered.app.state.auth_service.jwt_secret, 15, now=old)
    assert registered.get(ME, headers=bearer(expired)).status_code == 401


def test_me_with_token_signed_by_other_key(registered):
    user_id = users_in_db(registered)[0].id
    forged = create_access_token(user_id, "hujumchi-kaliti-" + "x" * 40, 15)
    assert registered.get(ME, headers=bearer(forged)).status_code == 401


def test_blocked_user_token_stops_working(registered):
    token = token_of(registered)
    set_active(registered, "ali_2026", False)
    assert registered.get(ME, headers=bearer(token)).status_code == 401


def test_401_in_cyrillic(client):
    assert client.get(ME, params={"script": "cyrl"}).json()["message"] == "Аввал тизимга киринг."


# ───────────────────────── sozlama ─────────────────────────

def test_app_refuses_to_start_without_jwt_secret(tmp_path, db_url, monkeypatch):
    monkeypatch.delenv("AIFM_JWT_SECRET")
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy"))
    settings = Settings(_env_file=None, model_passport=str(passport), database_url_override=db_url,
                        storage_dir=str(tmp_path / "st"))
    with pytest.raises(RuntimeError, match="AIFM_JWT_SECRET"):
        with TestClient(create_app(settings)):
            pass
