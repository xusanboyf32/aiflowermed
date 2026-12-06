"""Parollarni hash qilish va qoidalari."""

import time

import pytest

from app.auth.passwords import (
    MAX_LENGTH,
    common_passwords,
    hash_password,
    needs_rehash,
    password_problem,
    verify_dummy,
    verify_password,
)


def test_hash_is_not_the_password():
    h = hash_password("kuchli-parol-1")
    assert "kuchli-parol-1" not in h
    assert h.startswith("$argon2id$")


def test_same_password_gives_different_hashes():
    """Tuz (salt) tufayli: ikki odamning paroli bir xil bo'lsa ham, bazada buni ko'rib bo'lmaydi."""
    assert hash_password("bir-xil-parol") != hash_password("bir-xil-parol")


def test_verify():
    h = hash_password("kuchli-parol-1")
    assert verify_password(h, "kuchli-parol-1") is True
    assert verify_password(h, "kuchli-parol-2") is False
    assert verify_password(h, "Kuchli-parol-1") is False          # katta-kichik harf farq qiladi


@pytest.mark.parametrize("broken", ["", "matn", "$argon2id$buzilgan"])
def test_broken_hash_is_just_false(broken):
    assert verify_password(broken, "kuchli-parol-1") is False


def test_fresh_hash_does_not_need_rehash():
    assert needs_rehash(hash_password("kuchli-parol-1")) is False
    assert needs_rehash("buzilgan") is True


def test_dummy_verify_is_as_slow_as_real():
    """Timing attack'ga qarshi: "user yo'q" va "parol xato" bir xil vaqt olishi kerak."""
    h = hash_password("kuchli-parol-1")

    def took(fn) -> float:
        t0 = time.perf_counter()
        fn()
        return time.perf_counter() - t0

    real = min(took(lambda: verify_password(h, "xato-parol")) for _ in range(3))
    dummy = min(took(lambda: verify_dummy("xato-parol")) for _ in range(3))
    assert dummy > real * 0.5                                    # taxminan bir xil (shovqin uchun zaxira)


@pytest.mark.parametrize("password,username,problem", [
    ("qisqa1", None, "kamida 8"),
    ("x" * (MAX_LENGTH + 1), None, "oshmasin"),
    (" bo'shjoy-bilan", None, "bo'sh joy"),
    ("ali-parol-2026", "Ali", "username"),
    ("1234567890", None, "raqamlardan"),
])
def test_password_rules(password, username, problem):
    assert problem in password_problem(password, username)


@pytest.mark.parametrize("password", ["kuchli-parol-1", "Pomidor2026!", "faqat harflar parol", "x" * MAX_LENGTH])
def test_good_passwords(password):
    assert password_problem(password, "ali") is None


@pytest.mark.parametrize("password", [
    "password123", "qwerty123", "iloveyou", "sunshine1",      # dunyoda eng ko'p ishlatiladiganlar
    "PASSWORD123", "Qwerty123",                               # katta harf yordam bermaydi
    "parol123", "toshkent", "aiflowermed123", "pomidor123",   # mahalliy va saytga xos
])
def test_common_passwords_are_rejected(password):
    assert "keng tarqalgan" in password_problem(password)


def test_common_list_is_loaded_and_clean():
    common = common_passwords()
    assert len(common) > 30_000
    assert all(8 <= len(p) <= 128 and p == p.lower() for p in common)
    assert not any(p.startswith("#") for p in common)              # izoh qatorlari ro'yxatga kirmadi


def test_passwords_used_in_tests_are_not_common():
    """Testlardagi "yaxshi" parollar tasodifan ro'yxatda bo'lib qolmasin."""
    for p in ["kuchli-parol-1", "kuchli-parol-2", "boshqa-parol-1", "Pomidor2026!", "faqat harflar parol"]:
        assert p.lower() not in common_passwords()
