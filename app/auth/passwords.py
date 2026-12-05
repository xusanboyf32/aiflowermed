"""
Parollar: hash qilish, tekshirish, qoidalar.

Nega argon2?
    Parol bazada OCHIQ saqlanmaydi — faqat hash. Hash'dan parolni qaytarib bo'lmaydi,
    faqat "shu parolmi?" deb tekshirish mumkin.
    Oddiy sha256 juda TEZ: baza o'g'irlansa, videokarta sekundiga milliardlab parolni sinab ko'radi.
    argon2 ataylab SEKIN (~50 ms) va ko'p XOTIRA (64 MB) talab qiladi — buzish qimmatga tushadi.
    Har bir hash ichida tasodifiy "tuz" (salt) bor: bir xil parol ikki marta har xil hash beradi.

Hash ichida sozlamalar ham yoziladi ($argon2id$v=19$m=65536,t=3,p=4$...). Keyinchalik
sozlamalar kuchaytirilsa, needs_rehash() eski hash'larni topadi — login paytida yangilanadi.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_LENGTH = 8
# Yuqori chegara ham kerak: 1 MB "parol" yuborib, serverni hash hisoblash bilan band qilish mumkin
MAX_LENGTH = 128

_hasher = PasswordHasher()       # argon2id, RFC 9106 tavsiyasi: t=3, m=64 MB, p=4

# Foydalanuvchi topilmasa ham parol "tekshiriladi" — shu hash bilan (pastga qarang)
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """To'g'ri bo'lsa True. Hash buzilgan bo'lsa ham xato tashlamaydi — shunchaki False."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy(password: str) -> None:
    """
    Foydalanuvchi TOPILMAGANDA chaqiriladi.

    Busiz: "bunday user yo'q" javobi 1 ms da, "parol xato" esa 50 ms da qaytadi.
    Hujumchi javob vaqtini o'lchab, qaysi username'lar ro'yxatdan o'tganini bilib oladi
    (timing attack). Bu funksiya ikkala holatni bir xil sekin qiladi.
    """
    verify_password(_DUMMY_HASH, password)


def needs_rehash(password_hash: str) -> bool:
    """Hash eski sozlamalar bilan yaratilganmi — login paytida yangisiga almashtirish uchun."""
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def password_problem(password: str, username: str | None = None) -> str | None:
    """Parol qoidaga mos bo'lsa None, aks holda foydalanuvchiga ko'rsatiladigan sabab."""
    if len(password) < MIN_LENGTH:
        return f"Parol kamida {MIN_LENGTH} belgidan iborat bo'lsin."
    if len(password) > MAX_LENGTH:
        return f"Parol {MAX_LENGTH} belgidan oshmasin."
    if password.strip() != password:
        return "Parol boshida yoki oxirida bo'sh joy bo'lmasin."
    if username and username.lower() in password.lower():
        return "Parol ichida username bo'lmasin."
    if password.isdigit():
        return "Parol faqat raqamlardan iborat bo'lmasin."
    return None
