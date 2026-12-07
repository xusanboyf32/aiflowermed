"""
Chatda rasm: barg rasmi → bizning model tashxisi → LLM shu natija va kartochka asosida tushuntiradi.

Model — mitti test modeli (rang bo'yicha), LLM — FakeLLM. Shuning uchun internet ham, 16 MB model ham kerak emas.
    yashil barg, oddiy fon   → tomato_healthy
    ko'k fon markazda        → tomato_late_blight
"""

import json
import uuid

import pytest
from PIL import ImageFilter
from sqlalchemy import func, select

from app.chat.prompt import PHOTO_PLACEHOLDER, PHOTO_QUESTION
from app.db.models import Diagnosis, Message
from app.domain.review import ReviewInput
from app.llm.base import LLMOverloaded
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from app.repositories.diagnosis_repo import DiagnosisRepository
from tests.helpers.images import leaf_image, to_bytes
from tests.integration.test_api_conversations import login

URL = "/api/v1/conversations"
REPLY = "Rasmdagi barg sog'lom ko'rinadi."


def jpg(img=None, name="barg.jpg"):
    return ("files", (name, to_bytes(img or leaf_image()), "image/jpeg"))


def sick_leaf():
    """Mitti model markazdagi rangga qaraydi: ko'k fon → 2-toifa (conftest'da fitoftoroz).
    (Qizil fon emas: sifat tekshiruvi uni "pomidor mevasi" deb rad etadi.)"""
    return leaf_image(leaf_box=(20, 20, 250, 250), background=(60, 90, 200))


def prepare(client, username="ali"):
    h = login(client, username)
    fake = FakeLLM(REPLY, "groq")
    client.app.state.llm = FallbackLLM([fake], retry_delay=0)
    conv = client.post(URL, headers=h, json={}).json()
    return h, conv["id"], fake


def parse(r) -> list[tuple[str, dict]]:
    if r.headers.get("content-type", "").startswith("application/json"):
        return [("json", r.json())]
    events = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def send_photo(client, h, conv_id, *files, content=None):
    data = {"content": content} if content is not None else None
    r = client.post(f"{URL}/{conv_id}/messages/image", headers=h, files=list(files) or [jpg()], data=data)
    return r.status_code, parse(r)


def send_text(client, h, conv_id, text):
    r = client.post(f"{URL}/{conv_id}/messages", headers=h, json={"content": text})
    return r.status_code, parse(r)


def db(client, fn):
    async def _go():
        async with client.app.state.session_factory() as s:
            return await fn(s)
    return client.portal.call(_go)


def messages(client, conv_id) -> list[Message]:
    return db(client, lambda s: _all(s, select(Message).where(Message.conversation_id == uuid.UUID(conv_id))
                                      .order_by(Message.created_at)))


async def _all(s, query):
    return list((await s.execute(query)).scalars())


def diagnoses_count(client) -> int:
    async def _count(s):
        return (await s.execute(select(func.count()).select_from(Diagnosis))).scalar_one()
    return db(client, _count)


# ───────────────────────── asosiy oqim ─────────────────────────

def test_photo_is_diagnosed_and_explained(client):
    h, conv_id, fake = prepare(client)
    status, events = send_photo(client, h, conv_id)
    assert status == 200
    names = [e for e, _ in events]
    assert names[0] == "start" and names[-1] == "done"

    diag = events[0][1]["diagnosis"]                         # natija oqim BOSHIDA keladi — frontend darhol chizadi
    assert diag["status"] == "diagnosed"
    assert diag["disease_id"] == "tomato_healthy" and diag["name"] == "Sog'lom barg"
    assert 0 < diag["confidence"] <= 1
    assert diag["result_url"] == f"/api/v1/diagnoses/{diag['id']}"

    question, answer = messages(client, conv_id)
    assert question.content == PHOTO_PLACEHOLDER             # izohsiz rasm
    assert str(question.diagnosis_id) == diag["id"]          # xabar tashxisga bog'langan
    assert answer.content == REPLY and answer.status == "complete"

    sent = fake.calls[-1]
    assert sent[-1].content == PHOTO_QUESTION                # LLM'ga tushunarli savol ketadi
    assert "RASM TAHLILI" in sent[0].content and "barg sog'lom ko'rinadi" in sent[0].content


def test_photo_result_is_visible_on_diagnosis_page(client):
    h, conv_id, _ = prepare(client)
    _, events = send_photo(client, h, conv_id)
    diag = events[0][1]["diagnosis"]
    page = client.get(diag["result_url"]).json()             # o'sha tashxis /diagnoses orqali ham ochiladi
    assert page["id"] == diag["id"] and page["status"] == "diagnosed"


def test_disease_photo_gives_card_to_llm(client):
    h, conv_id, fake = prepare(client)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()))
    assert events[0][1]["diagnosis"]["disease_id"] == "tomato_late_blight"

    system = fake.calls[-1][0].content
    assert "Bizning rasm modeli natijasi: Fitoftoroz" in system
    assert "100% kafolat emasligini" in system
    assert "### Fitoftoroz" in system                       # kartochka qidiruvsiz, to'g'ridan-to'g'ri tashxisdan
    assert system.index("RASM TAHLILI") < system.index("BILIM BAZASI (agronom")
    assert [s["id"] for s in events[-1][1]["sources"]] == ["tomato_late_blight"]


def test_caption_is_the_question(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, content="  Bu kasallikmi? Nima qilay?  ")
    question, _ = messages(client, conv_id)
    assert question.content == "Bu kasallikmi? Nima qilay?"
    assert fake.calls[-1][-1].content == f"{PHOTO_QUESTION}\nMening izohim: Bu kasallikmi? Nima qilay?"


@pytest.mark.parametrize("caption", ["string", "salom", "Messi kim?"])
def test_any_caption_still_explains_photo(client, caption):
    """Izoh nima bo'lishidan qat'i nazar (Swagger "string" yuboradi) — LLM rasm natijasini tushuntiradi."""
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()), content=caption)
    sent = fake.calls[-1]
    assert sent[-1].content.startswith(PHOTO_QUESTION)
    assert "javobni rad etma" in sent[0].content


def test_first_photo_names_the_conversation(client):
    h, conv_id, _ = prepare(client)
    send_photo(client, h, conv_id)
    assert client.get(f"{URL}/{conv_id}", headers=h).json()["title"] == "Rasm: Sog'lom barg"


def test_history_shows_photo_message_with_diagnosis(client):
    h, conv_id, _ = prepare(client)
    _, events = send_photo(client, h, conv_id)
    items = client.get(f"{URL}/{conv_id}", headers=h).json()["messages"]["items"]
    assert items[0]["diagnosis_id"] == events[0][1]["diagnosis"]["id"]
    assert items[1]["diagnosis_id"] is None


# ───────────────────────── ishonch past → agronom ─────────────────────────

def test_low_confidence_is_not_guessed(make_client):
    with make_client(min_confidence=0.9999) as c:
        h, conv_id, fake = prepare(c)
        _, events = send_photo(c, h, conv_id)
        diag = events[0][1]["diagnosis"]
        assert diag["status"] == "pending_review"
        assert diag["disease_id"] is None and diag["name"] is None     # model taxmini mijozga ko'rsatilmaydi
        assert "agronom" in diag["message"]

        system = fake.calls[-1][0].content
        assert "Kasallik nomini AYTMA" in system
        assert "Rasmingiz allaqachon agronomga yuborildi" in system and "qayta yuborish shart emas" in system
        assert "rasmlarni KO'RMAYSAN" in system                         # rasmni o'zidan ta'riflamasin
        assert "### " not in system                                    # kartochka berilmaydi
        assert events[-1][1]["sources"] == []
        assert c.get(f"{URL}/{conv_id}", headers=h).json()["title"] == "Rasm tahlili"

        # Bot shu tashxisni agronomga yuboradi (notified_at bo'sh — outbox)
        d = c.portal.call(lambda: _get_diag(c, diag["id"]))
        assert d.status == "pending_review" and d.notified_at is None


async def _get_diag(client, diagnosis_id):
    async with client.app.state.session_factory() as s:
        return await s.get(Diagnosis, uuid.UUID(diagnosis_id))


# ───────────────────────── keyingi savollar ─────────────────────────

def test_follow_up_question_uses_photo_diagnosis(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "Qanday davolayman?")      # kasallik nomi yo'q savol

    sent = fake.calls[-1]
    system = sent[0].content
    assert "SUHBATDAGI RASM" in system and "Fitoftoroz" in system
    assert "qayta so'rama" in system
    assert events[-1][1]["sources"][0]["id"] == "tomato_late_blight"      # tashxis kartochkasi birinchi
    # tarixda rasmli xabar "rasm yubordim" bo'lib ko'rinadi (bazada esa "📎 Rasm yuborildi")
    assert sent[1].role == "user" and sent[1].content == PHOTO_QUESTION


def test_photo_caption_in_history_keeps_photo_context(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()), content="string")
    send_text(client, h, conv_id, "qanday davolayman")
    assert fake.calls[-1][1].content == f"{PHOTO_QUESTION}\nMening izohim: string"


def test_latest_photo_wins(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    send_photo(client, h, conv_id, jpg())                               # ikkinchi rasm — sog'lom
    send_text(client, h, conv_id, "Endi nima qilay?")
    system = fake.calls[-1][0].content
    assert "Sog'lom barg" in system and "natijasi: Fitoftoroz" not in system


def test_follow_up_after_agronomist_review(make_client):
    with make_client(min_confidence=0.9999) as c:
        h, conv_id, fake = prepare(c)
        _, events = send_photo(c, h, conv_id)
        diagnosis_id = uuid.UUID(events[0][1]["diagnosis"]["id"])

        async def _review():
            async with c.app.state.session_factory() as s:
                await DiagnosisRepository(s).save_review(
                    diagnosis_id, ReviewInput(image_labels=["tomato_late_blight"], note=None, new_disease=None,
                                              reviewer_id=1))
        c.portal.call(_review)

        _, events = send_text(c, h, conv_id, "Agronom nima dedi, endi nima qilay?")
        system = fake.calls[-1][0].content
        assert "AGRONOM XULOSASI" in system and "Fitoftoroz" in system
        assert events[-1][1]["sources"][0]["id"] == "tomato_late_blight"


def test_text_only_chat_has_no_photo_block(client):
    h, conv_id, fake = prepare(client)
    send_text(client, h, conv_id, "Pomidorni qachon ekish kerak?")
    system = fake.calls[-1][0].content
    assert "RASM TAHLILI:" not in system and "SUHBATDAGI RASM:" not in system   # rasm natijasi bloki yo'q


# ───────────────────────── xatolar ─────────────────────────

def test_blurry_photo_is_rejected_before_llm(client):
    h, conv_id, fake = prepare(client)
    blurry = leaf_image().filter(ImageFilter.GaussianBlur(6))
    status, [(_, body)] = send_photo(client, h, conv_id, jpg(), jpg(blurry, "xira.jpg"))
    assert status == 422 and body["code"] == "image_quality"
    assert [im["index"] for im in body["images"]] == [1]                # aynan qaysi rasm yomon
    assert fake.calls == []
    assert messages(client, conv_id) == [] and diagnoses_count(client) == 0


def test_foreign_conversation_is_404_and_nothing_saved(client):
    _, conv_id, _ = prepare(client, "ali")
    h_vali = login(client, "vali")
    status, [(_, body)] = send_photo(client, h_vali, conv_id)
    assert status == 404
    assert diagnoses_count(client) == 0                                 # begona suhbat uchun model ishlamadi


def test_llm_not_configured_runs_no_model(client):
    h, conv_id, _ = prepare(client)
    client.app.state.llm = FallbackLLM([])
    status, [(_, body)] = send_photo(client, h, conv_id)
    assert status == 503 and body["code"] == "llm_not_configured"
    assert diagnoses_count(client) == 0


def test_too_many_photos(client):
    h, conv_id, _ = prepare(client)
    status, [(_, body)] = send_photo(client, h, conv_id, *[jpg(name=f"{i}.jpg") for i in range(6)])
    assert status == 422 and body["code"] == "too_many_images"


def test_caption_too_long(client):
    h, conv_id, _ = prepare(client)
    status, [(_, body)] = send_photo(client, h, conv_id, content="a" * 2001)
    assert status == 422


def test_photo_requires_login(client):
    _, conv_id, _ = prepare(client)
    r = client.post(f"{URL}/{conv_id}/messages/image", files=[jpg()])
    assert r.status_code == 401


def test_llm_error_keeps_diagnosis(client):
    """LLM ishlamasa ham tashxis saqlanadi va start'da keladi — mijoz natijani baribir ko'radi."""
    h, conv_id, _ = prepare(client)
    client.app.state.llm = FallbackLLM([FakeLLM(fail=LLMOverloaded("503"), name="groq")], retry_delay=0)
    status, events = send_photo(client, h, conv_id)
    assert status == 200
    assert events[0][1]["diagnosis"]["status"] == "diagnosed"
    assert events[-1][0] == "error"
    assert diagnoses_count(client) == 1
