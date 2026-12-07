"""
Agronom javobi → o'sha chatga xabar + bildirishnoma; keyingi savollarda AI agronom xulosasiga tayanadi.

Agronom javobi bot o'rniga to'g'ridan-to'g'ri DiagnosisRepository.save_review orqali yoziladi —
bot aynan shu funksiyani chaqiradi (Telegram kerak emas).
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.chat.prompt import AGRONOMIST_KNOWLEDGE
from app.db.models import Message, Notification
from app.domain.review import NewDiseaseInput, ReviewInput
from app.knowledge.cards import DISCLAIMER
from app.repositories.diagnosis_repo import AlreadyReviewed, DiagnosisRepository
from tests.integration.test_api_conversations import login
from tests.integration.test_chat_images import URL, db, jpg, messages, prepare, send_photo, send_text

NOTIFY = "/api/v1/notifications"


@pytest.fixture
def unsure(make_client):
    """Model hech qachon ishonmaydi → har bir rasm agronomga ketadi."""
    with make_client(min_confidence=0.9999) as c:
        yield c


def photo(client, h, conv_id) -> uuid.UUID:
    _, events = send_photo(client, h, conv_id)
    diag = events[0][1]["diagnosis"]
    assert diag["status"] == "pending_review"
    return uuid.UUID(diag["id"])


def review(client, diagnosis_id, label, note=None, new_disease=None):
    async def _save(s):
        await DiagnosisRepository(s).save_review(
            diagnosis_id, ReviewInput(image_labels=[label], note=note, new_disease=new_disease, reviewer_id=7))
    db(client, _save)


def count(client, model) -> int:
    async def _c(s):
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()
    return db(client, _c)


# ───────────────────────── agronom xabari chatga tushadi ─────────────────────────

def test_review_is_posted_into_the_same_chat(unsure):
    h, conv_id, fake = prepare(unsure)
    diagnosis_id = photo(unsure, h, conv_id)
    calls_before = len(fake.calls)

    review(unsure, diagnosis_id, "tomato_late_blight", note="Pastki barglardan boshlangan.")

    *_, last = messages(unsure, conv_id)
    assert last.role == "agronomist" and last.status == "complete"
    assert last.diagnosis_id == diagnosis_id                       # frontend tashxis kartochkasini bog'laydi
    assert last.content.startswith("👨‍🌾 Agronom javobi:")
    assert "Fitoftoroz" in last.content
    assert "Izoh: Pastki barglardan boshlangan." in last.content     # agronom so'zi so'zma-so'z
    assert "savol" not in last.content.lower()                     # "savolingizni yozing" kabi ortiqcha gap yo'q
    assert len(fake.calls) == calls_before                         # AI o'zi avtomatik yozmaydi (pul ketmaydi)


def test_conversation_moves_to_top_after_review(unsure):
    h, first, _ = prepare(unsure)
    diagnosis_id = photo(unsure, h, first)
    second = unsure.post(URL, headers=h, json={}).json()["id"]     # keyinroq ochilgan suhbat — tepada
    assert unsure.get(URL, headers=h).json()["items"][0]["id"] == second

    review(unsure, diagnosis_id, "tomato_late_blight")
    assert unsure.get(URL, headers=h).json()["items"][0]["id"] == first


def test_not_tomato_leaf_asks_to_retake(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "not_tomato_leaf")
    last = messages(unsure, conv_id)[-1]
    assert "pomidor bargiga o'xshamaydi" in last.content and "qayta yuboring" in last.content
    n = unsure.get(NOTIFY, headers=h).json()["items"][0]
    assert n["text"] == "Agronom rasmingizga javob berdi: rasmni qayta yuborish kerak"


def test_new_disease_is_shown_with_disclaimer(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "unknown_disease",
           new_disease=NewDiseaseInput(name="Kulrang chirish", description="Barglarda kulrang mog'or.",
                                       treatment="Kasal barglarni olib tashlang, issiqxonani shamollating."))
    last = messages(unsure, conv_id)[-1]
    assert "Kulrang chirish" in last.content and "kulrang mog'or" in last.content
    assert "Davolash: Kasal barglarni olib tashlang" in last.content
    assert DISCLAIMER in last.content


# ───────────────────────── chatdan tashqari / chetki holatlar ─────────────────────────

def test_photo_outside_chat_posts_nothing(client):
    body = client.post("/api/v1/diagnoses", files=[jpg()]).json()     # chatsiz, alohida tashxis
    review(client, uuid.UUID(body["id"]), "tomato_late_blight")
    assert count(client, Message) == 0 and count(client, Notification) == 0


def test_deleted_conversation_does_not_break_review(unsure):
    h, conv_id, _ = prepare(unsure)
    diagnosis_id = photo(unsure, h, conv_id)
    assert unsure.delete(f"{URL}/{conv_id}", headers=h).status_code == 204
    review(unsure, diagnosis_id, "tomato_late_blight")              # xatosiz
    assert count(unsure, Notification) == 0


def test_second_review_does_not_duplicate(unsure):
    h, conv_id, _ = prepare(unsure)
    diagnosis_id = photo(unsure, h, conv_id)
    review(unsure, diagnosis_id, "tomato_late_blight")
    with pytest.raises(AlreadyReviewed):
        review(unsure, diagnosis_id, "tomato_healthy")
    assert [m.role for m in messages(unsure, conv_id)].count("agronomist") == 1
    assert count(unsure, Notification) == 1


# ───────────────────────── keyingi savollar: AI agronom xulosasiga tayanadi ─────────────────────────

def test_follow_up_uses_agronomist_conclusion(unsure):
    h, conv_id, fake = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight", note="Tez tarqalmoqda.")
    _, events = send_text(unsure, h, conv_id, "endi nima qilay")

    sent = fake.calls[-1]
    system = sent[0].content
    assert "AGRONOM XULOSASI" in system and "Fitoftoroz" in system
    assert "Agronom izohi: Tez tarqalmoqda." in system
    assert "qayta so'rama" in system
    assert events[-1][1]["sources"][0]["id"] == "tomato_late_blight"
    assert any(m.role == "assistant" and m.content.startswith("Agronom javobi: 👨‍🌾") for m in sent[1:])


def test_follow_up_about_new_disease_may_use_general_knowledge(unsure):
    h, conv_id, fake = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "unknown_disease",
           new_disease=NewDiseaseInput(name="Kulrang chirish", description="Barglarda kulrang mog'or.",
                                       treatment="Issiqxonani shamollating."))
    send_text(unsure, h, conv_id, "bu kasallik haqida ko'proq ma'lumot bering")

    system = fake.calls[-1][0].content
    assert "Nomi: Kulrang chirish" in system and "Issiqxonani shamollating." in system
    assert "o'z umumiy bilimingdan" in system                       # ChatGPT kabi umumiy bilim — ruxsat
    assert AGRONOMIST_KNOWLEDGE in system
    assert "aniq preparat (savdo nomi) aytma" not in system         # "kartochka yo'q" bloki chalg'itmaydi


def test_follow_up_after_retake_does_not_guess(unsure):
    h, conv_id, fake = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "undetermined")
    send_text(unsure, h, conv_id, "bu nima kasallik")
    system = fake.calls[-1][0].content
    assert "agronom rasmdan kasallikni aniqlay olmadi" in system and "Kasallik taxmin qilma" in system


# ───────────────────────── bildirishnomalar API ─────────────────────────

def test_notification_points_to_agronomist_message(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight")

    assert unsure.get(f"{NOTIFY}/unread-count", headers=h).json() == {"count": 1}
    body = unsure.get(NOTIFY, headers=h).json()
    assert body["unread_count"] == 1
    n = body["items"][0]
    assert n["kind"] == "agronomist_reply" and n["read_at"] is None
    assert n["text"] == "Agronom rasmingizga javob berdi: Fitoftoroz (kech fitoftoroz)"
    last = messages(unsure, conv_id)[-1]
    assert n["conversation_id"] == conv_id and n["message_id"] == str(last.id)   # bosilganda — aynan shu xabar


def test_mark_read(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight")
    n_id = unsure.get(NOTIFY, headers=h).json()["items"][0]["id"]

    assert unsure.post(f"{NOTIFY}/{n_id}/read", headers=h).status_code == 204
    assert unsure.get(f"{NOTIFY}/unread-count", headers=h).json() == {"count": 0}
    assert unsure.get(NOTIFY, headers=h, params={"unread_only": True}).json()["items"] == []
    assert unsure.get(NOTIFY, headers=h).json()["items"][0]["read_at"] is not None
    assert unsure.post(f"{NOTIFY}/{n_id}/read", headers=h).status_code == 204     # takroran — xato emas


def test_read_all(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight")
    review(unsure, photo(unsure, h, conv_id), "tomato_healthy")
    assert unsure.get(f"{NOTIFY}/unread-count", headers=h).json() == {"count": 2}
    assert unsure.post(f"{NOTIFY}/read-all", headers=h).status_code == 204
    assert unsure.get(f"{NOTIFY}/unread-count", headers=h).json() == {"count": 0}


def test_foreign_notification_is_hidden(unsure):
    h, conv_id, _ = prepare(unsure, "ali")
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight")
    n_id = unsure.get(NOTIFY, headers=h).json()["items"][0]["id"]

    h_vali = login(unsure, "vali")
    assert unsure.get(NOTIFY, headers=h_vali).json() == {"items": [], "unread_count": 0}
    assert unsure.post(f"{NOTIFY}/{n_id}/read", headers=h_vali).status_code == 404
    assert unsure.post(f"{NOTIFY}/{uuid.uuid4()}/read", headers=h_vali).status_code == 404
    assert unsure.get(f"{NOTIFY}/unread-count", headers=h).json() == {"count": 1}   # alining holati o'zgarmadi


def test_deleting_conversation_removes_its_notifications(unsure):
    h, conv_id, _ = prepare(unsure)
    review(unsure, photo(unsure, h, conv_id), "tomato_late_blight")
    unsure.delete(f"{URL}/{conv_id}", headers=h)
    assert unsure.get(NOTIFY, headers=h).json() == {"items": [], "unread_count": 0}


def test_notifications_require_login(client):
    assert client.get(NOTIFY).status_code == 401
    assert client.get(f"{NOTIFY}/unread-count").status_code == 401
