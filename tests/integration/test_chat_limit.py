"""
Kunlik savol limiti. Testda limit 3 (30 ta savol yuborib o'tirmaslik uchun) — mantiq bir xil.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Message
from app.llm.base import LLMOverloaded
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from tests.integration.test_api_conversations import login
from tests.integration.test_chat_images import (
    URL,
    db,
    diagnoses_count,
    messages,
    prepare,
    send_photo,
    send_text,
)

LIMIT = 3


@pytest.fixture
def c(make_client):
    with make_client(chat_daily_limit=LIMIT) as client:
        yield client


def ask(client, h, conv_id, n=1):
    for i in range(n):
        status, _ = send_text(client, h, conv_id, f"Pomidor bargi sarg'aydi {i}")
        assert status == 200


def add_answer(client, conv_id, status="complete", error_code=None, created_at=None):
    """Bazaga to'g'ridan-to'g'ri assistant javobi (kecha yozilgan / xatoli holatlarni yasash uchun)."""
    async def _add(s):
        s.add(Message(conversation_id=uuid.UUID(conv_id), role="assistant", content="javob", status=status,
                      error_code=error_code, created_at=created_at or datetime.now(timezone.utc)))
        await s.commit()
    db(client, _add)


def test_limit_blocks_after_n_questions(c):
    h, conv_id, fake = prepare(c)
    ask(c, h, conv_id, LIMIT)
    calls, saved = len(fake.calls), len(messages(c, conv_id))

    r = c.post(f"{URL}/{conv_id}/messages", headers=h, json={"content": "yana bitta"})
    assert r.status_code == 429
    assert r.json()["code"] == "daily_limit"
    assert "Bugungi 3 ta savol tugadi" in r.json()["message"]
    assert 0 < int(r.headers["Retry-After"]) <= 24 * 3600
    assert len(fake.calls) == calls                                  # AI chaqirilmadi (pul ketmadi)
    assert len(messages(c, conv_id)) == saved                        # hech narsa saqlanmadi


def test_photos_count_and_are_blocked_before_model(c):
    h, conv_id, _ = prepare(c)
    for _ in range(LIMIT):
        assert send_photo(c, h, conv_id)[0] == 200
    before = diagnoses_count(c)
    status, [(_, body)] = send_photo(c, h, conv_id)
    assert status == 429 and body["code"] == "daily_limit"
    assert diagnoses_count(c) == before                              # model ishlamadi, rasm saqlanmadi


def test_limit_is_per_user_across_conversations(c):
    h, conv1, _ = prepare(c, "ali")
    conv2 = c.post(URL, headers=h, json={}).json()["id"]
    ask(c, h, conv1, 2)
    ask(c, h, conv2, 1)
    assert send_text(c, h, conv2, "yana")[0] == 429                 # suhbat almashtirish limitni aylanmaydi

    h_vali = login(c, "vali")
    conv_vali = c.post(URL, headers=h_vali, json={}).json()["id"]
    assert send_text(c, h_vali, conv_vali, "salom, pomidor haqida")[0] == 200   # boshqa user — o'z limiti


def test_our_errors_are_not_counted(c):
    h, conv_id, _ = prepare(c)
    c.app.state.llm = FallbackLLM([FakeLLM(fail=LLMOverloaded("503"), name="groq")], retry_delay=0)
    for _ in range(LIMIT + 2):
        _, events = send_text(c, h, conv_id, "savol")
        assert events[-1][0] == "error"
    assert c.get(f"{URL}/usage", headers=h).json()["used"] == 0     # Groq ishlamadi — foydalanuvchi aybsiz


def test_client_disconnect_is_counted(c):
    h, conv_id, _ = prepare(c)
    add_answer(c, conv_id, status="failed", error_code="client_disconnected")
    add_answer(c, conv_id, status="failed", error_code="overloaded")
    assert c.get(f"{URL}/usage", headers=h).json()["used"] == 1


def test_yesterday_is_not_counted(c):
    h, conv_id, _ = prepare(c)
    for _ in range(LIMIT):
        add_answer(c, conv_id, created_at=datetime.now(timezone.utc) - timedelta(days=1, hours=1))
    assert c.get(f"{URL}/usage", headers=h).json()["used"] == 0
    assert send_text(c, h, conv_id, "bugungi savol")[0] == 200


def test_usage_endpoint(c):
    h, conv_id, _ = prepare(c)
    ask(c, h, conv_id, 2)
    body = c.get(f"{URL}/usage", headers=h).json()
    assert body["limit"] == LIMIT and body["used"] == 2 and body["remaining"] == 1
    resets = datetime.fromisoformat(body["resets_at"])
    assert resets.hour == 19 and resets.minute == 0                 # Toshkentda 00:00 = 19:00 UTC
    assert timedelta(0) < resets - datetime.now(timezone.utc) <= timedelta(days=1)


def test_usage_requires_login(c):
    assert c.get(f"{URL}/usage").status_code == 401


def test_default_limit_is_30(client):
    h, _, _ = prepare(client)
    assert client.get(f"{URL}/usage", headers=h).json()["limit"] == 30
