"""Parollarni hash qilish va qoidalari."""

import time

import pytest

from app.auth.passwords import (
    MAX_LENGTH,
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


@pytest.mark.parametrize("password,problem", [
    ("qisqa1", "kamida 8"),
    ("x" * (MAX_LENGTH + 1), "oshmasin"),
    ("aaaaaaaa", "bir xil belgi"),
    ("11111111111", "bir xil belgi"),
])
def test_password_rules(password, problem):
    assert problem in password_problem(password)


@pytest.mark.parametrize("password", [
    "kuchli-parol-1", "12345678", "password123", "parol123",   # kelishuv: oddiy parollar ham mumkin
    " boshida bo'sh joy", "aaaaaaab", "xy" * (MAX_LENGTH // 2),
])
def test_allowed_passwords(password):
    assert password_problem(password) is None
