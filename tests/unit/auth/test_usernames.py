"""Username qoidalari: istalgan belgilar, faqat uzunlik (3–32) cheklangan."""

import pytest

from app.auth.service import normalize_username, username_problem


def test_normalize():
    assert normalize_username("  Ali_2026 ") == "ali_2026"


@pytest.mark.parametrize("username", ["ali", "ali-vali", "2ali", "ali.vali", "алишер", "ali vali", "a" * 32])
def test_good(username):
    assert username_problem(username) is None


@pytest.mark.parametrize("username", ["al", "", "a" * 33])
def test_bad(username):
    assert "3–32" in username_problem(username)
