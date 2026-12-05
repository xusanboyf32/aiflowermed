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


def test_old_reviews_are_copied_to_images(tmp_path):
    """
    0003 migratsiyasi: eski javoblarda belgi butun tashxis uchun bitta edi.
    Yangilanishdan keyin u har bir rasmga ko'chishi kerak — o'qitish ma'lumoti yo'qolmasin.
    (Faqat SQLite'da: oddiy sinxron ulanish bilan ma'lumot qo'shish uchun.)
    """
    import sqlalchemy as sa

    path = tmp_path / "backfill.db"
    url = f"sqlite+aiosqlite:///{path}"
    assert alembic(url, "upgrade", "0002").returncode == 0

    engine = sa.create_engine(f"sqlite:///{path}")
    did = "0" * 32
    with engine.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO diagnoses (id, created_at, status, model_name, predicted_class, confidence, top, "
            "review_reasons, agronomist_answer, agronomist_label) VALUES (:id, '2026-12-01', 'reviewed', "
            "'m', 'tomato_late_blight', 0.5, '[]', '[]', 'eski javob', 'tomato_late_blight')"), {"id": did})
        for pos in (0, 1):
            conn.execute(sa.text(
                "INSERT INTO diagnosis_images (diagnosis_id, position, storage_path, predicted_class, "
                "confidence, quality) VALUES (:id, :pos, 'x', 'tomato_healthy', 0.5, '{}')"),
                {"id": did, "pos": pos})

    up = alembic(url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    with engine.connect() as conn:
        labels = conn.execute(sa.text("SELECT agronomist_label FROM diagnosis_images")).scalars().all()
    engine.dispose()
    assert labels == ["tomato_late_blight", "tomato_late_blight"]
