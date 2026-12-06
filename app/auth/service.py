"""
Auth biznes mantig'i: ro'yxatdan o'tish, login, joriy foydalanuvchi.

Router faqat HTTP bilan ishlaydi (cookie, status kod); qoidalar va qarorlar shu yerda.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool

from app.auth.passwords import hash_password, needs_rehash, password_problem, verify_dummy, verify_password
from app.auth.profile import ProfileError, clean_name, clean_phone
from app.auth.throttle import Locked, Rule, Throttler, retry_text
from app.auth.tokens import (
    MIN_SECRET_LENGTH,
    InvalidToken,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
)
from app.db.models import RefreshToken, User
from app.repositories.throttle_repo import ThrottleRepository
from app.repositories.token_repo import RefreshTokenRepository
from app.repositories.user_repo import UserRepository, UsernameTaken

USERNAME_MIN, USERNAME_MAX = 3, 32
_USERNAME = re.compile(r"^[a-z][a-z0-9_]*$")

BAD_CREDENTIALS = "Username yoki parol noto'g'ri."
SESSION_ENDED = "Sessiya tugagan. Qayta kiring."

# Ikki tab bir vaqtda refresh qilsa: ikkinchisi birinchisi ALLAQACHON almashtirgan tokenni yuboradi.
# Bu o'g'irlik emas. Shu soniyalar ichidagi qayta ishlatish — normal holat deb qabul qilinadi.
REUSE_GRACE_SECONDS = 30


class AuthError(Exception):
    """
    Mijozga ko'rsatiladigan xato: HTTP status, kod va o'zbekcha xabar.
    clear_cookie=True — javob bilan birga refresh cookie ham o'chiriladi (yaroqsiz token qolmasin).
    """

    def __init__(self, status_code: int, code: str, message: str, clear_cookie: bool = False,
                 retry_after: int | None = None):
        self.status_code, self.code, self.message = status_code, code, message
        self.clear_cookie = clear_cookie
        self.retry_after = retry_after          # 429 da: necha soniyadan keyin (Retry-After sarlavhasi)
        super().__init__(message)


def too_many(locked: Locked, what: str = "urinish") -> AuthError:
    return AuthError(429, "too_many_attempts",
                     f"Juda ko'p {what}. {retry_text(locked.retry_after)}dan keyin qayta urining.",
                     retry_after=locked.retry_after)


def normalize_username(username: str) -> str:
    """"  Ali_2026 " → "ali_2026". "Ali" va "ali" — bitta foydalanuvchi."""
    return username.strip().lower()


def username_problem(username: str) -> str | None:
    """Normallashtirilgan username uchun: mos bo'lsa None, aks holda sabab."""
    if not USERNAME_MIN <= len(username) <= USERNAME_MAX:
        return f"Username {USERNAME_MIN}–{USERNAME_MAX} belgidan iborat bo'lsin."
    if not _USERNAME.match(username):
        return "Username lotin harfi bilan boshlansin va faqat lotin harflari, raqam va _ dan iborat bo'lsin."
    return None


@dataclass(frozen=True)
class LoginResult:
    user: User
    access_token: str
    access_expires_in: int          # soniyada
    refresh_token: str              # cookie'ga yoziladi, javob tanasida qaytmaydi
    refresh_expires_in: int


@dataclass(frozen=True)
class Limits:
    login: Rule = Rule("login", 10, timedelta(hours=24), timedelta(hours=24))
    login_ip: Rule = Rule("login_ip", 100, timedelta(hours=1), timedelta(hours=1))
    register_ip: Rule = Rule("register_ip", 10, timedelta(hours=1), timedelta(hours=1))


class AuthService:
    def __init__(self, jwt_secret: str, access_minutes: int = 15, refresh_days: int = 3,
                 limits: Limits | None = None):
        if len(jwt_secret) < MIN_SECRET_LENGTH:
            raise RuntimeError(
                f"AIFM_JWT_SECRET .env da yo'q yoki juda qisqa (kamida {MIN_SECRET_LENGTH} belgi). Yarating:\n"
                '    python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        self.jwt_secret = jwt_secret
        self.access_minutes = access_minutes
        self.refresh_days = refresh_days
        self.limits = limits or Limits()

    # ───────────── ro'yxatdan o'tish ─────────────

    async def register(self, repo: UserRepository, username: str, password: str,
                       throttle: ThrottleRepository | None = None, ip: str = "unknown") -> User:
        rule = self.limits.register_ip
        key = rule.key(ip)
        if throttle and (locked := await Throttler(throttle).locked(rule, key, _now())):
            raise too_many(locked, "ro'yxatdan o'tish")
        username = normalize_username(username)
        if problem := username_problem(username):
            raise AuthError(422, "invalid_username", problem)
        if problem := password_problem(password, username):
            raise AuthError(422, "weak_password", problem)
        if await repo.get_by_username(username):
            raise AuthError(409, "username_taken", "Bu username band. Boshqasini tanlang.")

        # argon2 ~50 ms CPU — event loop'ni to'smasligi uchun alohida thread'da
        password_hash = await run_in_threadpool(hash_password, password)
        try:
            user = await repo.add(User(username=username, password_hash=password_hash))
        except UsernameTaken:            # tekshiruvdan keyin, bir vaqtda kimdir egallab oldi
            raise AuthError(409, "username_taken", "Bu username band. Boshqasini tanlang.") from None
        if throttle:                     # faqat MUVAFFAQIYATLI ochilgan hisoblar sanaladi
            await Throttler(throttle).hit(rule, key, _now())
            await throttle.session.commit()
        return user

    # ───────────── login ─────────────

    async def login(self, users: UserRepository, tokens: RefreshTokenRepository,
                    username: str, password: str,
                    throttle: ThrottleRepository | None = None, ip: str = "unknown") -> LoginResult:
        username = normalize_username(username)
        throttler = Throttler(throttle) if throttle else None
        user_key = self.limits.login.key(username, f"ip:{ip}")
        ip_key = self.limits.login_ip.key(ip)

        # 1. Qulf bormi? — parolni hash qilishdan OLDIN (bloklangan hujumchi CPU'ni ham band qilmasin)
        if throttler:
            for rule, key in ((self.limits.login, user_key), (self.limits.login_ip, ip_key)):
                if locked := await throttler.locked(rule, key, _now()):
                    raise too_many(locked)

        # 2. Parol tekshiruvi
        user = await users.get_by_username(username)
        if user is None:
            # Parol baribir "tekshiriladi" — javob vaqti bo'yicha username borligini bilib bo'lmasin
            await run_in_threadpool(verify_dummy, password)
            ok = False
        else:
            ok = await run_in_threadpool(verify_password, user.password_hash, password)

        if not ok:
            # "user yo'q" va "parol xato" — BIR XIL javob va BIR XIL hisob (qaysi biri ekanini aytmaymiz)
            if throttler:
                left, locked = await throttler.hit(self.limits.login, user_key, _now())
                _, ip_locked = await throttler.hit(self.limits.login_ip, ip_key, _now())
                await throttle.session.commit()
                if locked or ip_locked:
                    raise too_many(locked or ip_locked)
                if left <= 3:
                    raise AuthError(401, "invalid_credentials",
                                    f"{BAD_CREDENTIALS} Yana {left} ta urinish qoldi, keyin "
                                    f"{retry_text(int(self.limits.login.lock.total_seconds()))}ga bloklanadi.")
            raise AuthError(401, "invalid_credentials", BAD_CREDENTIALS)
        if not user.is_active:
            raise AuthError(403, "user_blocked", "Hisobingiz bloklangan. Administratorga murojaat qiling.")

        if throttler:
            await throttler.reset(user_key)         # to'g'ri parol — shu hisob+IP hisobi nolga
        if needs_rehash(user.password_hash):        # argon2 sozlamalari kuchaytirilgan bo'lsa
            user.password_hash = await run_in_threadpool(hash_password, password)
        now = datetime.now(timezone.utc)
        user.last_login_at = now

        raw = self._issue_refresh(tokens, user.id, family_id=uuid.uuid4(), now=now)   # yangi oila
        await users.commit()                        # last_login_at + token — bitta tranzaksiyada
        return self._result(user, raw, now)

    # ───────────── refresh (rotation) ─────────────

    async def refresh(self, users: UserRepository, tokens: RefreshTokenRepository,
                      raw_token: str | None) -> LoginResult:
        """
        Eski refresh token → yangi access + YANGI refresh (eskisi "ishlatilgan" bo'ladi).
        Har safar 3 kun qaytadan boshlanadi: saytdan foydalanib turgan odam chiqib ketmaydi.
        """
        if not raw_token:
            raise AuthError(401, "not_authenticated", "Avval tizimga kiring.")
        now = datetime.now(timezone.utc)
        token = await tokens.get_for_update(hash_refresh_token(raw_token))

        if token is None or token.revoked_at is not None or _utc(token.expires_at) <= now:
            raise AuthError(401, "invalid_refresh", SESSION_ENDED, clear_cookie=True)

        if token.used_at is not None:
            if now - _utc(token.used_at) > timedelta(seconds=REUSE_GRACE_SECONDS):
                # Ishlatilgan token qayta keldi → kimdir uning nusxasini olgan (o'g'irlik).
                # Kim haqiqiy egasi ekanini bilmaymiz — butun zanjir bekor, hamma qayta kiradi.
                await tokens.revoke_family(token.family_id, now)
                await tokens.commit()
                raise AuthError(401, "token_reused", "Xavfsizlik uchun sessiya yopildi. Qayta kiring.",
                                clear_cookie=True)
            # Grace oralig'i ichida: ikkinchi tab — o'sha oilaga yana bitta token beriladi

        user = await users.get(token.user_id)
        if user is None or not user.is_active:
            raise AuthError(401, "invalid_refresh", SESSION_ENDED, clear_cookie=True)

        token.used_at = token.used_at or now
        raw = self._issue_refresh(tokens, user.id, family_id=token.family_id, now=now)
        await tokens.commit()
        return self._result(user, raw, now)

    # ───────────── logout ─────────────

    async def logout(self, tokens: RefreshTokenRepository, raw_token: str | None) -> None:
        """
        Shu qurilmadagi sessiya (butun oila) bekor qilinadi. Boshqa qurilmalar — ta'sirlanmaydi.
        Token bo'lmasa yoki yaroqsiz bo'lsa ham xato emas: natija baribir "chiqildi".
        """
        if not raw_token:
            return
        token = await tokens.get_for_update(hash_refresh_token(raw_token))
        if token is not None:
            await tokens.revoke_family(token.family_id, datetime.now(timezone.utc))
            await tokens.commit()

    # ───────────── ichki ─────────────

    def _issue_refresh(self, tokens: RefreshTokenRepository, user_id: uuid.UUID,
                       family_id: uuid.UUID, now: datetime) -> str:
        raw, token_hash = new_refresh_token()
        tokens.add(RefreshToken(user_id=user_id, token_hash=token_hash, family_id=family_id,
                                expires_at=now + timedelta(days=self.refresh_days)))
        return raw

    def _result(self, user: User, raw_refresh: str, now: datetime) -> LoginResult:
        return LoginResult(
            user=user,
            access_token=create_access_token(user.id, self.jwt_secret, self.access_minutes, now),
            access_expires_in=self.access_minutes * 60,
            refresh_token=raw_refresh,
            refresh_expires_in=self.refresh_days * 24 * 3600,
        )

    # ───────────── profil ─────────────

    async def update_profile(self, users: UserRepository, user: User, changes: dict) -> User:
        """changes — faqat mijoz YUBORGAN maydonlar (PATCH). Bittasi xato bo'lsa — hech narsa saqlanmaydi."""
        labels = {"first_name": "Ism", "last_name": "Familiya"}
        cleaned = {}
        try:
            for field, value in changes.items():
                cleaned[field] = clean_phone(value) if field == "phone" else clean_name(value, labels[field])
        except ProfileError as e:
            raise AuthError(422, "invalid_profile", str(e)) from None
        for field, value in cleaned.items():
            setattr(user, field, value)
        await users.commit()
        return user

    # ───────────── parolni o'zgartirish ─────────────

    async def change_password(self, users: UserRepository, tokens: RefreshTokenRepository,
                              user: User, old_password: str, new_password: str,
                              current_refresh: str | None = None,
                              throttle: ThrottleRepository | None = None, ip: str = "unknown") -> LoginResult:
        """
        Eski parol tekshiriladi (xatolar login limitiga qo'shiladi — tokenni o'g'irlagan odam
        eski parolni terib topa olmasin). Muvaffaqiyatda:
            - boshqa qurilmalardagi HAMMA sessiya yopiladi (refresh tokenlar bekor),
            - password_changed_at — shundan oldingi access tokenlar ham darhol ishlamaydi,
            - joriy qurilmaga YANGI access token qaytariladi (eskisi ham endi yaroqsiz).
        """
        throttler = Throttler(throttle) if throttle else None
        key = self.limits.login.key(user.username, f"ip:{ip}")
        if throttler and (locked := await throttler.locked(self.limits.login, key, _now())):
            raise too_many(locked)

        if not await run_in_threadpool(verify_password, user.password_hash, old_password):
            if throttler:
                _, locked = await throttler.hit(self.limits.login, key, _now())
                await throttle.session.commit()
                if locked:
                    raise too_many(locked)
            # 401 emas: token to'g'ri, faqat eski parol xato (401 frontendni "qayta login"ga yuborardi)
            raise AuthError(400, "wrong_password", "Joriy parol noto'g'ri.")
        if new_password == old_password:
            raise AuthError(422, "weak_password", "Yangi parol eskisidan farq qilsin.")
        if problem := password_problem(new_password, user.username):
            raise AuthError(422, "weak_password", problem)

        now = _now()
        current = await tokens.get(hash_refresh_token(current_refresh)) if current_refresh else None
        keep = current.family_id if current and current.user_id == user.id and not current.revoked_at else None

        user.password_hash = await run_in_threadpool(hash_password, new_password)
        user.password_changed_at = now
        await tokens.revoke_all_for_user(user.id, now, keep_family=keep)
        if throttler:
            await throttler.reset(key)
        await users.commit()
        return LoginResult(
            user=user,
            access_token=create_access_token(user.id, self.jwt_secret, self.access_minutes, now),
            access_expires_in=self.access_minutes * 60,
            refresh_token="",                       # cookie o'zgarmaydi (joriy sessiya davom etadi)
            refresh_expires_in=0,
        )

    # ───────────── joriy foydalanuvchi ─────────────

    async def current_user(self, users: UserRepository, access_token: str | None) -> User:
        if not access_token:
            raise AuthError(401, "not_authenticated", "Avval tizimga kiring.")
        try:
            claims = decode_access_token(access_token, self.jwt_secret)
        except InvalidToken:
            raise AuthError(401, "invalid_token", "Sessiya tugagan yoki token yaroqsiz. Qayta kiring.") from None
        user = await users.get(claims.user_id)
        if user is None or not user.is_active:      # o'chirilgan yoki bloklangan — token kuchini yo'qotadi
            raise AuthError(401, "invalid_token", "Sessiya tugagan yoki token yaroqsiz. Qayta kiring.")
        if user.password_changed_at and claims.issued_at < int(_utc(user.password_changed_at).timestamp()):
            # Parol o'zgarishidan OLDIN berilgan token (o'g'irlangan bo'lishi mumkin) — yaroqsiz.
            # iat butun soniya, shuning uchun o'zgarish soniyasining boshi bilan solishtiramiz.
            raise AuthError(401, "invalid_token", "Parol o'zgartirilgan. Qayta kiring.")
        return user


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: datetime) -> datetime:
    """SQLite vaqt mintaqasini saqlamaydi — bazadan kelgan vaqtni UTC deb hisoblaymiz."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
