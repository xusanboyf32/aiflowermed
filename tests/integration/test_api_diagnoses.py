"""
API testlari: haqiqiy HTTP so'rovlar (TestClient), lekin mitti model bilan.

TestClient `with` bilan ochilganda ilovaning lifespan'i ishga tushadi —
ya'ni model xuddi haqiqiy serverdagidek ishga tushishda yuklanadi.
"""

import numpy as np
import pytest
from PIL import Image, ImageFilter

pytest.importorskip("onnx")
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers.images import leaf_image, to_bytes  # noqa: E402
from tests.helpers.tiny_model import make_model_dir  # noqa: E402

URL = "/api/v1/diagnoses"


@pytest.fixture
def make_client(tmp_path):
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy", "tomato_mosaic_virus"))

    def _make(**overrides):
        settings = Settings(model_passport=str(passport), **overrides)
        return TestClient(create_app(settings))
    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def jpg(img=None, name="barg.jpg"):
    return ("files", (name, to_bytes(img or leaf_image()), "image/jpeg"))


# ───────────────────────── tizim ─────────────────────────

def test_health_shows_loaded_model(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "model": "tiny"}


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert URL in client.get("/openapi.json").json()["paths"]


def test_docs_show_file_picker(client):
    """/docs'da matn maydoni emas, "Choose File" tugmasi chiqishi uchun format=binary kerak."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    body = next(v for k, v in schemas.items() if k.startswith("Body_create_diagnosis"))
    assert body["properties"]["files"]["items"]["format"] == "binary"


# ───────────────────────── muvaffaqiyatli tashxis ─────────────────────────

def test_good_leaf_photo_is_diagnosed(client):
    r = client.post(URL, files=[jpg()])
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["status"] == "diagnosed"
    assert body["images_count"] == 1
    assert body["model"] == "tiny"
    best = body["top"][0]
    assert best["disease_id"] == "tomato_healthy"            # mitti modelda: yashil kanal → 1-toifa
    assert best["name"] == "Sog'lom barg"                    # o'zbekcha nom
    assert 0 <= best["probability"] <= 1
    assert body["inference_ms"] >= 0


def test_several_photos_are_combined(client):
    r = client.post(URL, files=[jpg(name=f"{i}.jpg") for i in range(3)])
    assert r.status_code == 200
    assert r.json()["images_count"] == 3
    assert len(r.json()["per_image"]) == 3


def test_low_confidence_goes_to_review(make_client):
    with make_client(min_confidence=0.9999) as c:
        body = c.post(URL, files=[jpg()]).json()
    assert body["status"] == "needs_review"
    assert "low_confidence" in body["review_reasons"]
    assert "agronom" in body["message"]


# ───────────────────────── xatolar ─────────────────────────

def test_blurry_photo_returns_quality_error(client):
    blurry = leaf_image().filter(ImageFilter.GaussianBlur(6))
    r = client.post(URL, files=[jpg(), jpg(blurry, "xira.jpg")])

    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "image_quality"
    assert len(body["images"]) == 1                          # faqat 2-rasm yomon
    bad = body["images"][0]
    assert bad["index"] == 1
    assert bad["filename"] == "xira.jpg"
    assert "blurry" in [i["code"] for i in bad["issues"]]
    assert bad["issues"][0]["message"]                        # o'zbekcha ko'rsatma bor


def test_not_an_image(client):
    r = client.post(URL, files=[("files", ("hujjat.pdf", b"%PDF-1.4 ...", "application/pdf"))])
    assert r.status_code == 422
    assert r.json()["images"][0]["issues"][0]["code"] == "not_an_image"


def test_too_many_images(client):
    r = client.post(URL, files=[jpg(name=f"{i}.jpg") for i in range(6)])
    assert r.status_code == 422
    assert r.json()["code"] == "too_many_images"


def test_no_files(client):
    assert client.post(URL).status_code == 422


def test_file_too_large(make_client):
    with make_client(max_upload_mb=0.01) as c:                # 10 KB chegara
        big = to_bytes(Image.fromarray(np.random.default_rng(0).integers(0, 255, (400, 400, 3),
                                                                          dtype=np.uint8)))
        r = c.post(URL, files=[("files", ("katta.jpg", big, "image/jpeg"))])
    assert r.status_code == 413
    assert r.json()["code"] == "file_too_large"


def test_app_refuses_to_start_with_tampered_model(tmp_path):
    """Model fayli o'zgartirilgan bo'lsa — server umuman ishga tushmasligi kerak."""
    from app.ai.vision.classifier import ModelIntegrityError

    passport = make_model_dir(tmp_path)
    with open(tmp_path / "tiny.onnx", "ab") as f:
        f.write(b"\x00")
    with pytest.raises(ModelIntegrityError):
        with TestClient(create_app(Settings(model_passport=str(passport)))):
            pass
