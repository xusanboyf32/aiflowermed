"""
Integratsiya testlari uchun umumiy fixture'lar: haqiqiy ilova (TestClient) + toza baza.

AIFM_TEST_DATABASE_URL berilgan bo'lsa — PostgreSQL (CI), aks holda vaqtinchalik SQLite.
(test_api_diagnoses.py o'zining db_url/make_client'ini ishlatadi — modul fixture'i ustun turadi.)
"""

import asyncio
import os

import pytest

from app.core.config import Settings
from app.db.base import Base
from app.db.session import make_engine


def _run_on_db(url: str, fn) -> None:
    async def _go():
        engine = make_engine(url)
        async with engine.begin() as conn:
            await conn.run_sync(fn)
        await engine.dispose()
    asyncio.run(_go())


@pytest.fixture
def db_url(tmp_path):
    url = os.environ.get("AIFM_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    _run_on_db(url, lambda c: (Base.metadata.drop_all(c), Base.metadata.create_all(c)))
    yield url
    _run_on_db(url, Base.metadata.drop_all)


@pytest.fixture
def make_client(tmp_path, db_url):
    # onnx faqat mitti test modelini yasash uchun kerak — import shu yerda, butun papka skip bo'lmasin
    pytest.importorskip("onnx")
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.helpers.tiny_model import make_model_dir

    # mitti model 3 ta chiqish beradi (qizil, yashil, ko'k) — toifalar soni ham 3 bo'lsin.
    # yashil barg → sog'lom; ko'k fon markazda → fitoftoroz (chat rasm testlari shunga tayanadi)
    passport = make_model_dir(tmp_path, ("tomato_mosaic_virus", "tomato_healthy", "tomato_late_blight"))

    def _make(**overrides):
        # TestClient http:// orqali ishlaydi — Secure cookie'ni qaytarib yubormaydi, shuning uchun false
        overrides.setdefault("cookie_secure", False)
        settings = Settings(_env_file=None, model_passport=str(passport), database_url_override=db_url,
                            storage_dir=str(tmp_path / "storage"), **overrides)
        return TestClient(create_app(settings))
    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c
