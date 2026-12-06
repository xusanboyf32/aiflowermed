"""
Server eski bazada ishga tushmasligi kerak (fail fast).

Haqiqiy holat (2026-12-05): kodga users jadvali qo'shildi, `alembic upgrade head` unutildi —
server ishga tushdi, /auth/register esa 500 qaytardi. Endi server ishga tushishning o'zida
aniq xabar bilan to'xtaydi.
"""

import os
import subprocess
import sys

import pytest

pytest.importorskip("onnx")
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.db.schema_check import SchemaOutdated, code_heads  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers.tiny_model import make_model_dir  # noqa: E402


def alembic(url: str, *args: str) -> None:
    r = subprocess.run([sys.executable, "-m", "alembic", "-x", f"url={url}", *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def db_url(tmp_path):
    url = os.environ.get("AIFM_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'schema.db'}"
    yield url
    alembic(url, "downgrade", "base")


@pytest.fixture
def make_app(tmp_path, db_url):
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy"))
    return lambda: create_app(Settings(_env_file=None, model_passport=str(passport),
                                       database_url_override=db_url, storage_dir=str(tmp_path / "st"),
                                       check_migrations=True))


def test_app_refuses_to_start_on_outdated_database(make_app, db_url):
    alembic(db_url, "upgrade", "0003")                      # users jadvali hali yo'q

    with pytest.raises(SchemaOutdated) as e:
        with TestClient(make_app()):
            pass
    assert "alembic upgrade head" in str(e.value)
    [head] = code_heads()                                 # oxirgi migratsiya qaysi bo'lsa ham
    assert "0003" in str(e.value) and head in str(e.value)


def test_app_refuses_to_start_on_empty_database(make_app):
    with pytest.raises(SchemaOutdated, match="hech narsa"):
        with TestClient(make_app()):
            pass


def test_app_starts_on_current_database(make_app, db_url):
    alembic(db_url, "upgrade", "head")
    with TestClient(make_app()) as c:
        assert c.get("/health").status_code == 200
        assert c.post("/api/v1/auth/register",
                      json={"username": "ali", "password": "kuchli-parol-1"}).status_code == 201


def test_single_head():
    """Ikki branch'da parallel migratsiya yozilsa, "ikki bosh" paydo bo'ladi — darhol bilinsin."""
    assert len(code_heads()) == 1
