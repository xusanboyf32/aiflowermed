"""
Frontend uchun kerakli narsalar: yuborilgan rasmni qaytarish va CORS (frontend boshqa manzildan murojaat qiladi).
"""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.helpers.images import leaf_image, to_bytes
from tests.integration.test_chat_images import jpg, prepare, send_photo

FRONT = "http://localhost:5173"


def diagnose(client, *images) -> dict:
    files = [("files", (f"{i}.jpg", data, "image/jpeg")) for i, data in enumerate(images)]
    r = client.post("/api/v1/diagnoses", files=files)
    assert r.status_code == 201, r.text
    return r.json()


# ───────────────────────── rasmlar ─────────────────────────

def test_uploaded_image_is_returned_as_is(client):
    data = to_bytes(leaf_image())
    body = diagnose(client, data)
    url = body["image_urls"][0]
    assert url.endswith(f"/api/v1/diagnoses/{body['id']}/images/0")

    r = client.get(url)
    assert r.status_code == 200
    assert r.content == data                                       # bayt-bayt o'sha rasm
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "max-age" in r.headers["cache-control"]


def test_png_keeps_its_type(client):
    r = client.post("/api/v1/diagnoses", files=[("files", ("barg.png", to_bytes(leaf_image(), "PNG"), "image/png"))])
    assert client.get(r.json()["image_urls"][0]).headers["content-type"] == "image/png"


def test_every_image_has_url(client):
    body = diagnose(client, to_bytes(leaf_image()), to_bytes(leaf_image()))
    assert len(body["image_urls"]) == 2
    assert all(client.get(u).status_code == 200 for u in body["image_urls"])


def test_get_diagnosis_also_has_image_urls(client):
    body = diagnose(client, to_bytes(leaf_image()))
    assert client.get(f"/api/v1/diagnoses/{body['id']}").json()["image_urls"] == body["image_urls"]


@pytest.mark.parametrize("path,status", [
    ("{id}/images/5", 404),                                        # bunday tartib raqamli rasm yo'q
    ("00000000-0000-4000-8000-000000000000/images/0", 404),        # bunday tashxis yo'q
    ("{id}/images/-1", 422),
    ("not-a-uuid/images/0", 422),
])
def test_image_errors(client, path, status):
    body = diagnose(client, to_bytes(leaf_image()))
    assert client.get("/api/v1/diagnoses/" + path.format(id=body["id"])).status_code == status


def test_chat_photo_start_event_has_image_urls(client):
    h, conv_id, _ = prepare(client)
    _, events = send_photo(client, h, conv_id, jpg(), jpg(name="2.jpg"))
    urls = events[0][1]["diagnosis"]["image_urls"]
    assert len(urls) == 2
    assert all(client.get(u).status_code == 200 for u in urls)


# ───────────────────────── CORS ─────────────────────────

def preflight(client, origin=FRONT):
    return client.options("/api/v1/auth/login", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})


def test_cors_allows_configured_frontend(make_client):
    with make_client(cors_origins=[FRONT + "/"]) as c:              # oxiridagi "/" ham to'g'ri tushuniladi
        r = preflight(c)
        assert r.status_code == 200
        assert r.headers["access-control-allow-origin"] == FRONT
        assert r.headers["access-control-allow-credentials"] == "true"   # refresh cookie uchun
        r = c.get("/health", headers={"Origin": FRONT})
        assert r.headers["access-control-allow-origin"] == FRONT


def test_cors_rejects_other_sites(make_client):
    with make_client(cors_origins=[FRONT]) as c:
        assert "access-control-allow-origin" not in preflight(c, "https://yomon-sayt.uz").headers


def test_cors_off_by_default(client):
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": FRONT}).headers


def test_wildcard_origin_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])
