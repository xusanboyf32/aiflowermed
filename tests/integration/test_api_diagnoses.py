"""
API testlari: haqiqiy HTTP so'rovlar (TestClient), lekin mitti model bilan.

TestClient `with` bilan ochilganda ilovaning lifespan'i ishga tushadi —
ya'ni model xuddi haqiqiy serverdagidek ishga tushishda yuklanadi.
"""

import asyncio
import uuid

import numpy as np
import pytest
from PIL import Image, ImageFilter

pytest.importorskip("onnx")
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.domain.review import NewDiseaseInput, ReviewInput  # noqa: E402
from app.repositories.diagnosis_repo import DiagnosisRepository  # noqa: E402
from app.i18n.translit import to_cyrillic  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers.images import leaf_image, to_bytes  # noqa: E402
from tests.helpers.knowledge import draft_copy  # noqa: E402
from tests.helpers.tiny_model import make_model_dir  # noqa: E402

URL = "/api/v1/diagnoses"


def create_tables(url: str) -> None:
    async def _create():
        engine = make_engine(url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()
    asyncio.run(_create())


@pytest.fixture
def db_url(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'api.db'}"
    create_tables(url)
    return url


@pytest.fixture
def make_client(tmp_path, db_url):
    passport = make_model_dir(tmp_path, ("tomato_late_blight", "tomato_healthy", "tomato_mosaic_virus"))

    def _make(**overrides):
        # _env_file=None — sizning .env faylingiz testga aralashmasin (aniq, versiyaga bog'liq emas)
        settings = Settings(_env_file=None, model_passport=str(passport), database_url_override=db_url,
                            storage_dir=str(tmp_path / "storage"), **overrides)
        return TestClient(create_app(settings))
    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def review(client, diagnosis_id, *labels, note=None, new_disease=None):
    """Agronom javobini to'g'ridan-to'g'ri bazaga yozadi (botni chetlab)."""
    async def _save():
        async with client.app.state.session_factory() as session:
            await DiagnosisRepository(session).save_review(
                uuid.UUID(diagnosis_id),
                ReviewInput(image_labels=list(labels), note=note, new_disease=new_disease, reviewer_id=1))
    client.portal.call(_save)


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
    assert r.status_code == 201, r.text
    body = r.json()

    assert body["status"] == "diagnosed"
    assert uuid.UUID(body["id"]).version == 4
    assert body["result_url"].endswith(f"/api/v1/diagnoses/{body['id']}")
    assert body["agronomist"] is None
    assert body["images_count"] == 1
    assert body["model"] == "tiny"
    best = body["top"][0]
    assert best["disease_id"] == "tomato_healthy"            # mitti modelda: yashil kanal → 1-toifa
    assert best["name"] == "Sog'lom barg"                    # o'zbekcha nom
    assert 0 <= best["probability"] <= 1


def test_diseased_photo_decides_the_result(client):
    """Sog'lom + kasal barg → umumiy natija kasal (o'rtacha emas). Ziddiyat ham emas."""
    # Mitti model rasm markazining rangiga qaraydi: markazi ko'k fon → 2-toifa (mozaika)
    bluish = leaf_image(leaf_box=(20, 20, 250, 250), background=(60, 90, 200))
    r = client.post(URL, files=[jpg(name="1.jpg"), jpg(bluish, "2.jpg")])
    assert r.status_code == 201, r.text
    body = r.json()
    assert [p["disease_id"] for p in body["per_image"]] == ["tomato_healthy", "tomato_mosaic_virus"]
    assert body["top"][0]["disease_id"] == "tomato_mosaic_virus"
    assert "images_disagree" not in body["review_reasons"]


def test_several_photos_are_combined(client):
    r = client.post(URL, files=[jpg(name=f"{i}.jpg") for i in range(3)])
    assert r.status_code == 201
    assert r.json()["images_count"] == 3
    assert len(r.json()["per_image"]) == 3


def test_low_confidence_goes_to_review(make_client):
    with make_client(min_confidence=0.9999) as c:
        body = c.post(URL, files=[jpg()]).json()
    assert body["status"] == "pending_review"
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
        with TestClient(create_app(Settings(_env_file=None, model_passport=str(passport)))):
            pass


# ───────────────────────── saqlash va natija havolasi ─────────────────────────

def test_result_can_be_opened_later(client):
    created = client.post(URL, files=[jpg(), jpg(name="ikkinchi.jpg")]).json()

    r = client.get(f"{URL}/{created['id']}")
    assert r.status_code == 200
    fetched = r.json()
    assert fetched == created                       # POST va GET bir xil ko'rinadi


def test_images_are_saved_to_storage(client, tmp_path):
    created = client.post(URL, files=[jpg(), jpg(name="b.png")]).json()
    folder = tmp_path / "storage" / "diagnoses" / created["id"]
    assert sorted(p.name for p in folder.iterdir()) == ["0.jpg", "1.png"]


def test_malicious_filename_cannot_escape_storage(client, tmp_path):
    """'../../' bilan serverdagi boshqa fayl ustiga yozib bo'lmasligi kerak (path traversal)."""
    created = client.post(URL, files=[jpg(name="../../../evil.jpg")]).json()
    assert not (tmp_path.parent / "evil.jpg").exists()
    assert (tmp_path / "storage" / "diagnoses" / created["id"] / "0.jpg").exists()


def test_rejected_photos_are_not_saved(client, tmp_path):
    blurry = leaf_image().filter(ImageFilter.GaussianBlur(6))
    client.post(URL, files=[jpg(blurry)])
    assert not (tmp_path / "storage").exists()


def test_unknown_id_returns_404(client):
    r = client.get(f"{URL}/{uuid.uuid4()}")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


def test_invalid_id_returns_422(client):
    assert client.get(f"{URL}/123").status_code == 422


def test_agronomist_answer_appears_on_result_page(make_client):
    """Agronom javob bergach (Telegram orqali), foydalanuvchi o'z havolasida uni ko'radi."""
    with make_client(min_confidence=0.9999) as c:
        created = c.post(URL, files=[jpg(), jpg(name="2.jpg")]).json()
        assert created["status"] == "pending_review"
        review(c, created["id"], "tomato_healthy", "tomato_late_blight", note="Pastki barglardan boshlangan.")
        result = c.get(f"{URL}/{created['id']}").json()

    assert result["status"] == "reviewed"
    assert result["message"] == "Agronom javob berdi."
    a = result["agronomist"]
    assert a["label"] == "tomato_late_blight"                       # umumiy xulosa — eng xavflisi
    assert a["label_name"] == "Fitoftoroz (kech fitoftoroz)"
    assert a["note"] == "Pastki barglardan boshlangan."
    assert a["answered_at"]
    assert [im["agronomist_label"] for im in result["per_image"]] == ["tomato_healthy", "tomato_late_blight"]


def test_not_tomato_leaf_shows_retake_message(make_client):
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        review(c, created["id"], "not_tomato_leaf")
        result = c.get(f"{URL}/{created['id']}").json()
    assert result["message"].startswith("🚫")
    assert result["advice"] is None
    assert result["agronomist"]["note"] is None


def test_new_disease_is_shown_with_disclaimer(make_client):
    nd = NewDiseaseInput("Pomidor kuyasi", "Barg ichida oqish yo'llar, keyin barg quriydi.",
                         "Feromon tutqichlar va insektitsid.")
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        review(c, created["id"], "unknown_disease", new_disease=nd)
        result = c.get(f"{URL}/{created['id']}").json()
    assert result["advice"] is None
    new = result["agronomist"]["new_disease"]
    assert new["name"] == "Pomidor kuyasi"
    assert "agro-do'kondagi mutaxassis" in new["disclaimer"]


# ───────────────────────── kartochka (tavsiya) ─────────────────────────

def test_draft_cards_are_hidden_from_customers(make_client, tmp_path):
    """Tasdiqlanmagan (draft) kartochka — mijozga chiqmasligi kerak."""
    with make_client(knowledge_dir=str(draft_copy(tmp_path))) as c:
        body = c.post(URL, files=[jpg()]).json()
    assert body["status"] == "diagnosed"
    assert body["advice"] is None


def test_draft_cards_visible_only_when_allowed(make_client, tmp_path):
    with make_client(knowledge_dir=str(draft_copy(tmp_path)), show_draft_cards=True) as c:
        advice = c.post(URL, files=[jpg()]).json()["advice"]
    assert advice is not None and advice["approved"] is False


def test_diagnosed_result_has_approved_advice(client):
    """Haqiqiy kartochkalar tasdiqlangan — mijoz sukut bo'yicha tavsiyani ko'radi."""
    body = client.post(URL, files=[jpg()]).json()
    again = client.get(body["result_url"].split("testserver")[-1]).json()
    advice = body["advice"]
    assert advice["disease_id"] == body["top"][0]["disease_id"]
    assert advice["source"] == "model"
    assert advice["approved"] is True
    assert advice["card"]["name_uz"] == body["top"][0]["name"]
    assert advice["text"]
    assert again["advice"] == advice                      # GET ham xuddi shu javobni beradi


def test_pending_review_has_no_advice(make_client):
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        body = c.post(URL, files=[jpg()]).json()
    assert body["status"] == "pending_review"
    assert body["advice"] is None


def test_reviewed_result_uses_agronomist_label_card(make_client):
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        review(c, created["id"], "tomato_late_blight", note="Barg orqasida oq g'ubor bor.")
        result = c.get(f"{URL}/{created['id']}").json()

    advice = result["advice"]
    assert advice["source"] == "agronomist"
    assert advice["disease_id"] == "tomato_late_blight"
    assert "Agronom xulosasi" in advice["text"]
    assert "oq g'ubor bor" in advice["text"]
    assert "agro-do'kondagi mutaxassis" in advice["text"]


def test_undetermined_label_shows_only_agronomist_answer(make_client):
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        review(c, created["id"], "undetermined", note="Rasm juda uzoqdan olingan.")
        result = c.get(f"{URL}/{created['id']}").json()

    assert result["advice"] is None
    assert "qayta suratga oling" in result["message"]
    assert result["agronomist"]["note"] == "Rasm juda uzoqdan olingan."


# ───────────────────────── lotin / kirill ─────────────────────────

CYRL = {"script": "cyrl"}


def test_latin_is_default(make_client):
    with make_client(show_draft_cards=True) as c:
        body = c.post(URL, files=[jpg()]).json()
        again = c.get(f"{URL}/{body['id']}", params={"script": "latn"}).json()
    assert body["message"] == "Tahlil tayyor."
    assert again == body                                      # ?script=latn — sukut bilan bir xil


def test_cyrillic_result(make_client):
    with make_client(show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        lat = c.get(f"{URL}/{created['id']}").json()
        cyr = c.get(f"{URL}/{created['id']}", params=CYRL).json()

    assert cyr["message"] == "Таҳлил тайёр."
    assert cyr["top"][0]["name"] == to_cyrillic(lat["top"][0]["name"])
    # Raqamlar, id'lar, ehtimollar — o'zgarmaydi
    assert cyr["id"] == lat["id"] and cyr["top"][0]["disease_id"] == lat["top"][0]["disease_id"]
    assert cyr["top"][0]["probability"] == lat["top"][0]["probability"]

    card_l, card_c = lat["advice"]["card"], cyr["advice"]["card"]
    assert card_c["summary"] == to_cyrillic(card_l["summary"])
    assert card_c["name_latin"] == card_l["name_latin"]       # ilmiy nom — lotinda
    assert [t["product_examples"] for t in card_c["treatment"]] == \
        [t["product_examples"] for t in card_l["treatment"]]  # dori nomlari — lotinda
    assert [t["active_ingredients"] for t in card_c["treatment"]] == \
        [t["active_ingredients"] for t in card_l["treatment"]]
    if card_l["name_latin"]:                                  # sog'lom bargda ilmiy nom yo'q
        assert f"Илмий номи: {card_l['name_latin']}" in cyr["advice"]["text"]
    for t in card_l["treatment"]:                             # matn ichida ham lotinda qoladi
        for product in t["product_examples"]:
            assert product in cyr["advice"]["text"]


def test_post_can_answer_in_cyrillic(make_client):
    with make_client(show_draft_cards=True) as c:
        body = c.post(URL, files=[jpg()], params=CYRL).json()
    assert body["message"] == "Таҳлил тайёр."


def test_agronomist_answer_in_cyrillic(make_client):
    with make_client(min_confidence=0.9999, show_draft_cards=True) as c:
        created = c.post(URL, files=[jpg()]).json()
        review(c, created["id"], "unknown_disease", note="Barg orqasida oq g'ubor bor.",
               new_disease=NewDiseaseInput("Pomidor kuyasi", "Barg ichida oqish yo'llar paydo bo'ladi.",
                                           "Feromon tutqichlar osing."))
        result = c.get(f"{URL}/{created['id']}", params=CYRL).json()

    agro = result["agronomist"]
    assert agro["label"] == "unknown_disease"                 # id — o'zgarmaydi
    assert agro["note"] == "Барг орқасида оқ ғубор бор."
    assert agro["new_disease"]["name"] == "Помидор куяси"
    assert result["per_image"][0]["agronomist_label_name"] == "🆕 Янги касаллик"


def test_errors_in_cyrillic(client):
    blurry = leaf_image().filter(ImageFilter.GaussianBlur(6))
    body = client.post(URL, files=[jpg(blurry, "xira.jpg")], params=CYRL).json()
    assert body["code"] == "image_quality"                    # kod — o'zgarmaydi
    assert body["message"].startswith("Расм сифати")
    assert body["images"][0]["filename"] == "xira.jpg"
    assert not any(ch.isascii() and ch.isalpha() for ch in body["images"][0]["issues"][0]["message"])

    assert client.get(f"{URL}/{uuid.uuid4()}", params=CYRL).json()["message"].startswith("Бундай")


def test_unknown_script_is_rejected(client):
    assert client.get(f"{URL}/{uuid.uuid4()}", params={"script": "arab"}).status_code == 422
