"""
Profil maydonlari: ism, familiya, telefon — tekshirish va bir xil ko'rinishga keltirish.

Telefon har xil yoziladi:  +998 90 123-45-67 · 998901234567 · 90 123 45 67 · (90)1234567
Bazada doim bitta ko'rinish: +998901234567 — qidirish, solishtirish, SMS yuborish uchun.
"""

from __future__ import annotations

import re

NAME_MAX = 50
# Lotin + kirill (o'zbekcha harflar bilan), apostrof, defis, bo'sh joy. Harf bilan boshlanadi.
_NAME = re.compile(r"^[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ][A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ' -]*$")
_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ‘’`´"})


class ProfileError(ValueError):
    """Foydalanuvchiga ko'rsatiladigan sabab (o'zbekcha)."""


def clean_name(value: str | None, what: str) -> str | None:
    """"  ro‘zimurod  " → "ro'zimurod". Bo'sh satr → None (maydonni tozalash)."""
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value.translate(_APOSTROPHES)).strip()
    if not value:
        return None
    if len(value) > NAME_MAX:
        raise ProfileError(f"{what} {NAME_MAX} belgidan oshmasin.")
    if not _NAME.match(value) or "''" in value or "--" in value:
        raise ProfileError(f"{what} faqat harflardan iborat bo'lsin (' va - belgilari mumkin).")
    return value


def clean_phone(value: str | None) -> str | None:
    """Har xil yozuv → "+998XXXXXXXXX". Bo'sh → None. O'zbekiston raqami bo'lmasa — ProfileError."""
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    if re.search(r"[^\d\s()+-]", raw):
        raise ProfileError("Telefon raqamida faqat raqamlar bo'lsin. Masalan: +998 90 123 45 67")
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 9:                     # 90 123 45 67 — kod yozilmagan
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        raise ProfileError("O'zbekiston telefon raqamini kiriting. Masalan: +998 90 123 45 67")
    return "+" + digits
