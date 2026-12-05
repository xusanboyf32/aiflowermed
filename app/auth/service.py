"""
Auth biznes mantig'i: ro'yxatdan o'tish (keyingi bosqichlarda — login, tokenlar).

Router faqat HTTP bilan ishlaydi; qoidalar va qarorlar shu yerda.
"""

from __future__ import annotations

import re

from fastapi.concurrency import run_in_threadpool

from app.auth.passwords import hash_password, password_problem
from app.db.models import User
from app.repositories.user_repo import UserRepository, UsernameTaken

USERNAME_MIN, USERNAME_MAX = 3, 32
_USERNAME = re.compile(r"^[a-z][a-z0-9_]*$")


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


class AuthService:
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
