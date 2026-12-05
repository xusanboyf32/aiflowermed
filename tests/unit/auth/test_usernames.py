"""Username qoidalari."""

import pytest

from app.auth.service import normalize_username, username_problem


def test_normalize():
    assert normalize_username("  Ali_2026 ") == "ali_2026"


@pytest.mark.parametrize("username", ["ali", "ali_2026", "a" * 32, "pomidor_ustasi"])
def test_good(username):
    assert username_problem(username) is None


@pytest.mark.parametrize("username,problem", [
    ("al", "3–32"),
    ("a" * 33, "3–32"),
    ("2ali", "harfi bilan boshlansin"),
    ("_ali", "harfi bilan boshlansin"),
    ("ali-2026", "faqat lotin"),
    ("ali 2026", "faqat lotin"),
    ("алишер", "harfi bilan boshlansin"),
])
def test_bad(username, problem):
    assert problem in username_problem(username)
