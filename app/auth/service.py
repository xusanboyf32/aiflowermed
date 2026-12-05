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
from app.auth.tokens import MIN_SECRET_LENGTH, InvalidToken, create_access_token, decode_access_token, \
    new_refresh_token
from app.db.models import RefreshToken, User
from app.repositories.token_repo import RefreshTokenRepository
from app.repositories.user_repo import UserRepository, UsernameTaken

USERNAME_MIN, USERNAME_MAX = 3, 32
_USERNAME = re.compile(r"^[a-z][a-z0-9_]*$")

BAD_CREDENTIALS = "Username yoki parol noto'g'ri."


class AuthError(Exception):
    """Mijozga ko'rsatiladigan xato: HTTP status, kod va o'zbekcha xabar."""

    def __init__(self, status_code: int, code: str, message: str):
        self.status_code, self.code, self.message = status_code, code, message
        super().__init__(message)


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


class AuthService:
    def __init__(self, jwt_secret: str, access_minutes: int = 15, refresh_days: int = 3):
        if len(jwt_secret) < MIN_SECRET_LENGTH:
            raise RuntimeError(
                f"AIFM_JWT_SECRET .env da yo'q yoki juda qisqa (kamida {MIN_SECRET_LENGTH} belgi). Yarating:\n"
                '    python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        self.jwt_secret = jwt_secret
        self.access_minutes = access_minutes
        self.refresh_days = refresh_days

    # ───────────── ro'yxatdan o'tish ─────────────

    async def register(self, repo: UserRepository, username: str, password: str) -> User:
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
            return await repo.add(User(username=username, password_hash=password_hash))
        except UsernameTaken:            # tekshiruvdan keyin, bir vaqtda kimdir egallab oldi
            raise AuthError(409, "username_taken", "Bu username band. Boshqasini tanlang.") from None

    # ───────────── login ─────────────

    async def login(self, users: UserRepository, tokens: RefreshTokenRepository,
                    username: str, password: str) -> LoginResult:
        user = await users.get_by_username(normalize_username(username))
        if user is None:
            # Parol baribir "tekshiriladi" — javob vaqti bo'yicha username borligini bilib bo'lmasin
            await run_in_threadpool(verify_dummy, password)
            raise AuthError(401, "invalid_credentials", BAD_CREDENTIALS)
        if not await run_in_threadpool(verify_password, user.password_hash, password):
            # "user yo'q" va "parol xato" — BIR XIL javob (qaysi biri ekanini aytmaymiz)
            raise AuthError(401, "invalid_credentials", BAD_CREDENTIALS)
        if not user.is_active:
            raise AuthError(403, "user_blocked", "Hisobingiz bloklangan. Administratorga murojaat qiling.")

        if needs_rehash(user.password_hash):        # argon2 sozlamalari kuchaytirilgan bo'lsa
            user.password_hash = await run_in_threadpool(hash_password, password)
        now = datetime.now(timezone.utc)
        user.last_login_at = now

        raw, token_hash = new_refresh_token()
        tokens.add(RefreshToken(user_id=user.id, token_hash=token_hash, family_id=uuid.uuid4(),
                                expires_at=now + timedelta(days=self.refresh_days)))
        await users.commit()                        # last_login_at + token — bitta tranzaksiyada

        return LoginResult(
            user=user,
            access_token=create_access_token(user.id, self.jwt_secret, self.access_minutes, now),
            access_expires_in=self.access_minutes * 60,
            refresh_token=raw,
            refresh_expires_in=self.refresh_days * 24 * 3600,
        )

    # ───────────── joriy foydalanuvchi ─────────────

    async def current_user(self, users: UserRepository, access_token: str | None) -> User:
        if not access_token:
            raise AuthError(401, "not_authenticated", "Avval tizimga kiring.")
        try:
            user_id = decode_access_token(access_token, self.jwt_secret)
        except InvalidToken:
            raise AuthError(401, "invalid_token", "Sessiya tugagan yoki token yaroqsiz. Qayta kiring.") from None
        user = await users.get(user_id)
        if user is None or not user.is_active:      # o'chirilgan yoki bloklangan — token kuchini yo'qotadi
            raise AuthError(401, "invalid_token", "Sessiya tugagan yoki token yaroqsiz. Qayta kiring.")
        return user
