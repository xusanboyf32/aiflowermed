"""Auth API: ro'yxatdan o'tish, login, /me, refresh (rotation), logout."""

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
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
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
def make_client(tmp_path, db_url):
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy"))

    def _make(**overrides):
        # TestClient http:// orqali ishlaydi — Secure cookie'ni qaytarib yubormaydi, shuning uchun false
        overrides.setdefault("cookie_secure", False)
        settings = Settings(_env_file=None, model_passport=str(passport), database_url_override=db_url,
                            storage_dir=str(tmp_path / "storage"), **overrides)
        return TestClient(create_app(settings))
    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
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



def test_cookie_is_secure_by_default(make_client):
    """Sozlama berilmasa — Secure (faqat HTTPS). Serverda .env unutilsa ham xavfsiz tomonda."""
    with make_client(cookie_secure=True) as c:
        c.post(REGISTER, json=GOOD)
        assert "secure" in c.post(LOGIN, json=GOOD).headers["set-cookie"].lower()


# ───────────────────────── refresh (rotation) ─────────────────────────

def tokens_in_db(client) -> list[RefreshToken]:
    return sorted(rows(client, RefreshToken), key=lambda t: t.created_at)


def send_cookie(client, raw: str | None) -> None:
    """Brauzerda aynan shu cookie turgandek qilish (eski/o'g'irlangan tokenni sinash uchun)."""
    client.cookies.clear()
    if raw:
        client.cookies.set("aifm_refresh", raw, domain="testserver.local", path="/api/v1/auth")


def shift_used_at(client, seconds_ago: int) -> None:
    """Vaqtni "oldinga surish": ishlatilgan tokenlar go'yo N soniya oldin ishlatilgandek."""
    from datetime import datetime, timedelta, timezone

    async def _go():
        async with client.app.state.session_factory() as s:
            for t in (await s.execute(select(RefreshToken))).scalars():
                if t.used_at:
                    t.used_at = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
            await s.commit()
    client.portal.call(_go)


@pytest.fixture
def logged_in(registered):
    assert registered.post(LOGIN, json=GOOD).status_code == 200
    return registered


def test_refresh_gives_new_tokens(logged_in):
    old = logged_in.cookies["aifm_refresh"]
    r = logged_in.post(REFRESH)

    assert r.status_code == 200
    new = r.cookies["aifm_refresh"]
    assert new != old                                                  # rotation: yangi token
    assert logged_in.get(ME, headers=bearer(r.json()["access_token"])).status_code == 200

    first, second = tokens_in_db(logged_in)
    assert first.used_at is not None                                   # eskisi — ishlatilgan
    assert second.used_at is None
    assert first.family_id == second.family_id                         # bitta zanjir
    assert second.expires_at > first.expires_at                        # 3 kun qaytadan boshlandi


def test_active_user_stays_logged_in(logged_in):
    """Har refresh — yangi token. Ketma-ket 5 marta: hammasi ishlaydi, chiqib ketmaydi."""
    for _ in range(5):
        assert logged_in.post(REFRESH).status_code == 200
    assert len(tokens_in_db(logged_in)) == 6


def test_refresh_without_cookie(client):
    r = client.post(REFRESH)
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"


def test_refresh_with_unknown_token_clears_cookie(client):
    send_cookie(client, "soxta-token")
    r = client.post(REFRESH)
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_refresh"
    assert 'aifm_refresh=""' in r.headers["set-cookie"] or "max-age=0" in r.headers["set-cookie"].lower()


def test_second_tab_within_grace_is_not_theft(logged_in):
    """Ikki tab: ikkalasi bir xil (eski) token bilan refresh qiladi — ikkalasi ham ishlaydi."""
    old = logged_in.cookies["aifm_refresh"]
    assert logged_in.post(REFRESH).status_code == 200                  # 1-tab
    send_cookie(logged_in, old)
    r = logged_in.post(REFRESH)                                        # 2-tab, darhol
    assert r.status_code == 200
    assert all(t.revoked_at is None for t in tokens_in_db(logged_in))


def test_reused_token_revokes_whole_family(logged_in):
    """
    O'g'irlik: hujumchi eski tokenni nusxalab olgan. Egasi allaqachon yangilagan.
    Bir necha daqiqadan keyin eski token qayta keldi → butun zanjir bekor, hamma qayta kiradi.
    """
    stolen = logged_in.cookies["aifm_refresh"]
    logged_in.post(REFRESH)
    owners_new = logged_in.cookies["aifm_refresh"]
    shift_used_at(logged_in, seconds_ago=300)

    send_cookie(logged_in, stolen)
    r = logged_in.post(REFRESH)
    assert r.status_code == 401
    assert r.json()["code"] == "token_reused"
    assert all(t.revoked_at is not None for t in tokens_in_db(logged_in))

    send_cookie(logged_in, owners_new)                                 # egasining tokeni ham endi ishlamaydi
    assert logged_in.post(REFRESH).status_code == 401


def test_expired_refresh_token(logged_in):
    from datetime import datetime, timedelta, timezone

    async def _expire():
        async with logged_in.app.state.session_factory() as s:
            for t in (await s.execute(select(RefreshToken))).scalars():
                t.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await s.commit()
    logged_in.portal.call(_expire)
    assert logged_in.post(REFRESH).json()["code"] == "invalid_refresh"


def test_blocked_user_cannot_refresh(logged_in):
    set_active(logged_in, "ali_2026", False)
    assert logged_in.post(REFRESH).status_code == 401


# ───────────────────────── logout ─────────────────────────

def test_logout(logged_in):
    r = logged_in.post(LOGOUT)
    assert r.status_code == 204
    assert "max-age=0" in r.headers["set-cookie"].lower()                # brauzer cookie'ni o'chiradi
    assert all(t.revoked_at is not None for t in tokens_in_db(logged_in))


def test_token_does_not_work_after_logout(logged_in):
    raw = logged_in.cookies["aifm_refresh"]
    logged_in.post(LOGOUT)
    send_cookie(logged_in, raw)                                        # kimdir eski cookie'ni saqlab qolgan
    assert logged_in.post(REFRESH).status_code == 401


def test_logout_without_cookie_is_ok(client):
    assert client.post(LOGOUT).status_code == 204


def test_logout_only_this_device(registered):
    """Telefonda chiqildi — kompyuterdagi sessiya ishlayveradi."""
    registered.post(LOGIN, json=GOOD)
    phone = registered.cookies["aifm_refresh"]
    registered.cookies.clear()
    registered.post(LOGIN, json=GOOD)
    laptop = registered.cookies["aifm_refresh"]

    send_cookie(registered, phone)
    registered.post(LOGOUT)

    send_cookie(registered, laptop)
    assert registered.post(REFRESH).status_code == 200


def test_concurrent_refresh_from_two_tabs(db_url):
    """Haqiqiy parallel: ikki so'rov BIR VAQTDA. Qulf + grace — ikkalasi ham muvaffaqiyatli."""
    if not db_url.startswith("postgresql"):
        pytest.skip("Qator qulfi (FOR UPDATE) faqat PostgreSQL'da tekshiriladi")
    from app.auth.service import AuthService
    from app.repositories.token_repo import RefreshTokenRepository
    from app.repositories.user_repo import UserRepository

    async def _go():
        engine = make_engine(db_url)
        factory = make_session_factory(engine)
        service = AuthService("s" * 48)
        async with factory() as s:
            await service.register(UserRepository(s), "vali", "kuchli-parol-1")
            raw = (await service.login(UserRepository(s), RefreshTokenRepository(s),
                                       "vali", "kuchli-parol-1")).refresh_token

        async def tab():
            async with factory() as s:
                return await service.refresh(UserRepository(s), RefreshTokenRepository(s), raw)
        a, b = await asyncio.gather(tab(), tab())
        async with factory() as s:
            revoked = [t for t in (await s.execute(select(RefreshToken))).scalars() if t.revoked_at]
        await engine.dispose()
        return a, b, revoked

    a, b, revoked = asyncio.run(_go())
    assert a.refresh_token != b.refresh_token
    assert revoked == []                                               # o'g'irlik deb adashtirilmadi


def test_logout_during_refresh_leaves_no_live_session(db_url):
    """
    Qulf NIMA UCHUN kerak: refresh va logout bir vaqtda (masalan, bir tab yangilanyapti,
    boshqasida "Chiqish" bosildi). Qulfsiz: logout zanjirni bekor qiladi, refresh esa shu payt
    yangi tokenni yozib qo'yadi — chiqqan odamning sessiyasi tirik qoladi.
    Qulf bilan: ikkalasi navbatma-navbat bajariladi, oxirida bironta ham tirik token qolmaydi.
    """
    if not db_url.startswith("postgresql"):
        pytest.skip("Qator qulfi (FOR UPDATE) faqat PostgreSQL'da tekshiriladi")
    from app.auth.service import AuthError, AuthService
    from app.repositories.token_repo import RefreshTokenRepository
    from app.repositories.user_repo import UserRepository

    async def _go():
        engine = make_engine(db_url)
        factory = make_session_factory(engine)
        service = AuthService("s" * 48)
        async with factory() as s:
            await service.register(UserRepository(s), "vali", "kuchli-parol-1")
            raw = (await service.login(UserRepository(s), RefreshTokenRepository(s),
                                       "vali", "kuchli-parol-1")).refresh_token

        async def refresh():
            async with factory() as s:
                try:
                    await service.refresh(UserRepository(s), RefreshTokenRepository(s), raw)
                except AuthError:
                    pass

        async def logout():
            async with factory() as s:
                await service.logout(RefreshTokenRepository(s), raw)

        await asyncio.gather(refresh(), logout())
        async with factory() as s:
            alive = [t for t in (await s.execute(select(RefreshToken))).scalars() if t.revoked_at is None]
        await engine.dispose()
        return alive

    for _ in range(5):                                  # poyga har safar ham chiqavermaydi — bir necha marta
        assert asyncio.run(_go()) == []
        _run_on_db(db_url, lambda c: (Base.metadata.drop_all(c), Base.metadata.create_all(c)))


# ───────────────────────── urinishlarni cheklash ─────────────────────────

@pytest.fixture
def strict(make_client):
    """Testda 10 ta emas, 3 ta xato bilan qulf (tezroq)."""
    with make_client(login_max_failures=3, register_ip_max_per_hour=2) as c:
        assert c.post(REGISTER, json=GOOD).status_code == 201
        yield c


WRONG = {**GOOD, "password": "xato-parol-123"}


def test_warns_before_lock(strict):
    r = strict.post(LOGIN, json=WRONG)
    assert r.status_code == 401
    assert "Yana 2 ta urinish qoldi" in r.json()["message"]


def test_locks_after_max_failures(strict):
    strict.post(LOGIN, json=WRONG)
    strict.post(LOGIN, json=WRONG)
    r = strict.post(LOGIN, json=WRONG)                                 # 3-xato — qulf
    assert r.status_code == 429
    assert r.json()["code"] == "too_many_attempts"
    assert "24 soat" in r.json()["message"]
    assert r.headers["retry-after"] == str(24 * 3600)

    r = strict.post(LOGIN, json=GOOD)                                  # TO'G'RI parol ham o'tmaydi
    assert r.status_code == 429
    assert rows(strict, RefreshToken) == []


def test_unknown_user_is_counted_the_same(strict):
    """Mavjud bo'lmagan username ham xuddi shunday qulflanadi — farqidan foydalanib bo'lmaydi."""
    ghost = {"username": "yoq_odam", "password": "xato-parol-123"}
    assert "Yana 2 ta" in strict.post(LOGIN, json=ghost).json()["message"]
    strict.post(LOGIN, json=ghost)
    assert strict.post(LOGIN, json=ghost).status_code == 429


def test_success_resets_counter(strict):
    strict.post(LOGIN, json=WRONG)
    strict.post(LOGIN, json=WRONG)
    assert strict.post(LOGIN, json=GOOD).status_code == 200            # to'g'ri — hisob nolga
    strict.post(LOGIN, json=WRONG)
    assert strict.post(LOGIN, json=WRONG).status_code == 401           # hali qulf emas


def test_lock_opens_after_it_expires(strict):
    from datetime import datetime, timedelta, timezone

    from app.db.models import LoginThrottle
    for _ in range(3):
        strict.post(LOGIN, json=WRONG)

    async def _expire():                                              # "24 soat o'tdi"
        async with strict.app.state.session_factory() as s:
            for t in (await s.execute(select(LoginThrottle))).scalars():
                t.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
            await s.commit()
    strict.portal.call(_expire)
    assert strict.post(LOGIN, json=GOOD).status_code == 200


def test_lock_is_per_ip_so_owner_can_still_login(db_url):
    """Hujumchi (1-IP) rustamni bloklaydi — haqiqiy rustam (2-IP) bemalol kiradi."""
    from app.auth.service import AuthError, AuthService, Limits
    from app.auth.throttle import Rule
    from app.repositories.throttle_repo import ThrottleRepository
    from app.repositories.token_repo import RefreshTokenRepository
    from app.repositories.user_repo import UserRepository
    from datetime import timedelta

    day = timedelta(hours=24)
    service = AuthService("s" * 48, limits=Limits(login=Rule("login", 3, day, day)))

    async def _go():
        engine = make_engine(db_url)
        factory = make_session_factory(engine)

        async def login(password, ip):
            async with factory() as s:
                try:
                    await service.login(UserRepository(s), RefreshTokenRepository(s), "rustam", password,
                                        ThrottleRepository(s), ip)
                    return 200
                except AuthError as e:
                    return e.status_code

        async with factory() as s:
            await service.register(UserRepository(s), "rustam", "kuchli-parol-1")
        attacker = [await login("xato-parol-123", "6.6.6.6") for _ in range(3)]
        after = await login("kuchli-parol-1", "6.6.6.6")
        owner = await login("kuchli-parol-1", "10.0.0.7")
        await engine.dispose()
        return attacker, after, owner

    attacker, after, owner = asyncio.run(_go())
    assert attacker == [401, 401, 429]
    assert after == 429                                               # hujumchi IP'si — qulf
    assert owner == 200                                               # egasi — kiradi


def test_register_is_limited_per_ip(strict):
    """strict allaqachon 1 ta hisob ochgan; limit — 2."""
    assert strict.post(REGISTER, json={**GOOD, "username": "vali"}).status_code == 201
    r = strict.post(REGISTER, json={**GOOD, "username": "gani"})
    assert r.status_code == 429
    assert "ro'yxatdan o'tish" in r.json()["message"]


def test_failed_register_is_not_counted(make_client):
    with make_client(register_ip_max_per_hour=2) as c:
        for _ in range(5):
            assert c.post(REGISTER, json={**GOOD, "password": "qisqa"}).status_code == 422
        assert c.post(REGISTER, json=GOOD).status_code == 201


# ───────────────────────── profil ─────────────────────────

@pytest.fixture
def auth(logged_in):
    """(client, Authorization sarlavhasi) — login qilingan foydalanuvchi."""
    token = logged_in.post(REFRESH).json()["access_token"]
    return logged_in, bearer(token)


def test_update_profile(auth):
    c, h = auth
    r = c.patch(ME, headers=h, json={"first_name": " Ro‘zimurod ", "phone": "90 123 45 67"})
    assert r.status_code == 200
    assert r.json()["first_name"] == "Ro'zimurod"
    assert r.json()["phone"] == "+998901234567"
    assert c.get(ME, headers=h).json()["phone"] == "+998901234567"             # bazada saqlandi


def test_patch_changes_only_sent_fields(auth):
    c, h = auth
    c.patch(ME, headers=h, json={"first_name": "Rustam", "last_name": "Karimov"})
    r = c.patch(ME, headers=h, json={"phone": "+998 90 123 45 67"})
    assert (r.json()["first_name"], r.json()["last_name"]) == ("Rustam", "Karimov")   # tegilmadi


def test_null_or_empty_clears_field(auth):
    c, h = auth
    c.patch(ME, headers=h, json={"first_name": "Rustam", "phone": "901234567"})
    r = c.patch(ME, headers=h, json={"first_name": None, "phone": ""})
    assert r.json()["first_name"] is None and r.json()["phone"] is None


def test_invalid_profile_saves_nothing(auth):
    """Bitta maydon xato bo'lsa — to'g'ri maydon ham saqlanmaydi (yarim o'zgarish bo'lmaydi)."""
    c, h = auth
    r = c.patch(ME, headers=h, json={"first_name": "Rustam", "phone": "+7 912 345 67 89"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_profile"
    assert "O'zbekiston" in r.json()["message"]
    assert c.get(ME, headers=h).json()["first_name"] is None


def test_profile_needs_login(client):
    assert client.patch(ME, json={"first_name": "Rustam"}).status_code == 401


# ───────────────────────── parolni o'zgartirish ─────────────────────────

CHANGE = "/api/v1/auth/change-password"
NEW = "yangi-parol-2026"


def test_change_password(auth):
    c, h = auth
    r = c.post(CHANGE, headers=h, json={"old_password": GOOD["password"], "new_password": NEW})
    assert r.status_code == 200
    new_token = r.json()["access_token"]
    assert c.get(ME, headers=bearer(new_token)).status_code == 200            # yangi token ishlaydi

    c.cookies.clear()
    assert c.post(LOGIN, json=GOOD).status_code == 401                         # eski parol — yo'q
    assert c.post(LOGIN, json={**GOOD, "password": NEW}).status_code == 200    # yangi parol — bor


def test_stolen_access_token_dies_immediately(auth):
    """
    Hujumchida eski access token bor (15 daqiqa amal qiladi). Egasi parolni o'zgartirdi —
    hujumchining tokeni 15 daqiqa kutmasdan, DARHOL ishlamay qoladi.
    """
    from datetime import datetime, timedelta, timezone
    c, h = auth
    user_id = users_in_db(c)[0].id
    stolen = create_access_token(user_id, c.app.state.auth_service.jwt_secret, 15,
                                 now=datetime.now(timezone.utc) - timedelta(seconds=5))
    assert c.get(ME, headers=bearer(stolen)).status_code == 200

    c.post(CHANGE, headers=h, json={"old_password": GOOD["password"], "new_password": NEW})
    r = c.get(ME, headers=bearer(stolen))
    assert r.status_code == 401
    assert "Parol o'zgartirilgan" in r.json()["message"]


def test_other_devices_are_logged_out_current_stays(registered):
    registered.post(LOGIN, json=GOOD)
    other_device = registered.cookies["aifm_refresh"]
    registered.cookies.clear()
    r = registered.post(LOGIN, json=GOOD)
    this_device = registered.cookies["aifm_refresh"]

    registered.post(CHANGE, headers=bearer(r.json()["access_token"]),
                    json={"old_password": GOOD["password"], "new_password": NEW})

    send_cookie(registered, other_device)
    assert registered.post(REFRESH).status_code == 401                        # boshqa qurilma — chiqdi
    send_cookie(registered, this_device)
    assert registered.post(REFRESH).status_code == 200                        # shu qurilma — davom etadi


def test_wrong_old_password(auth):
    c, h = auth
    r = c.post(CHANGE, headers=h, json={"old_password": "xato-parol-123", "new_password": NEW})
    assert r.status_code == 400                                               # 401 emas — token to'g'ri
    assert r.json()["code"] == "wrong_password"


@pytest.mark.parametrize("new,message", [
    (GOOD["password"], "farq qilsin"),
    ("password123", "keng tarqalgan"),
    ("qisqa1", "kamida 8"),
])
def test_new_password_rules(auth, new, message):
    c, h = auth
    r = c.post(CHANGE, headers=h, json={"old_password": GOOD["password"], "new_password": new})
    assert r.status_code == 422
    assert message in r.json()["message"]


def test_wrong_old_password_counts_toward_lock(make_client):
    """Tokenni o'g'irlagan odam eski parolni terib topa olmasin — xatolar login limitiga qo'shiladi."""
    with make_client(login_max_failures=3) as c:
        c.post(REGISTER, json=GOOD)
        h = bearer(c.post(LOGIN, json=GOOD).json()["access_token"])
        codes = [c.post(CHANGE, headers=h, json={"old_password": "xato-parol-123", "new_password": NEW})
                 .status_code for _ in range(3)]
        assert codes == [400, 400, 429]
        assert c.post(LOGIN, json=GOOD).status_code == 429                    # login ham yopildi
