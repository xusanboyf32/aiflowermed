"""
Migratsiya testlari.

1. Bo'sh bazaga hamma migratsiyalar xatosiz qo'llanadi va orqaga qaytariladi.
2. "Drift" yo'q: modellar (models.py) va migratsiyalar bir xil tuzilmani tasvirlaydi.
   Kimdir modelga ustun qo'shib, migratsiya yozishni unutsa — shu test qizaradi.
"""

import os
import subprocess
import sys

import pytest


@pytest.fixture
def db_url(tmp_path):
    return os.environ.get("AIFM_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'mig.db'}"


def alembic(url: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "alembic", "-x", f"url={url}", *args],
                          capture_output=True, text=True)


def test_upgrade_and_downgrade(db_url):
    up = alembic(db_url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    down = alembic(db_url, "downgrade", "base")
    assert down.returncode == 0, down.stderr
    up_again = alembic(db_url, "upgrade", "head")
    assert up_again.returncode == 0, up_again.stderr
    alembic(db_url, "downgrade", "base")


def test_models_match_migrations(db_url):
    assert alembic(db_url, "upgrade", "head").returncode == 0
    check = alembic(db_url, "check")
    alembic(db_url, "downgrade", "base")
    assert check.returncode == 0, "Modellar o'zgargan, lekin migratsiya yozilmagan:\n" + check.stdout + check.stderr
