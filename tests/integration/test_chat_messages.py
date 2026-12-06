"""
Savol yuborish → AI javobi (SSE oqimi). Haqiqiy LLM o'rniga FakeLLM: internet va pul kerak emas,
javob har safar bir xil, xatolarni ham xohlagancha yasash mumkin.
"""

import json
import uuid

import pytest
from sqlalchemy import select

from app.chat.prompt import SYSTEM_PROMPT
from app.db.models import Conversation, Message
from app.llm.base import LLMInterrupted, LLMOverloaded, LLMRateLimited
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from tests.integration.test_api_conversations import login

URL = "/api/v1/conversations"
REPLY = "Bu fitoftoroz bo'lishi mumkin. Kasal barglarni olib tashlang."


@pytest.fixture
def chat(client):
    """(client, sarlavha, suhbat id, soxta LLM)."""
    h = login(client, "ali")
    fake = FakeLLM(REPLY, "groq")
    client.app.state.llm = FallbackLLM([fake], retry_delay=0)
    conv = client.post(URL, headers=h, json={}).json()
    return client, h, conv["id"], fake


def send(client, h, conv_id, text) -> tuple[int, list[tuple[str, dict]]]:
    r = client.post(f"{URL}/{conv_id}/messages", headers=h, json={"content": text})
    if r.headers.get("content-type", "").startswith("application/json"):
        return r.status_code, [("json", r.json())]
    events = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return r.status_code, events


def db_messages(client, conv_id) -> list[Message]:
    async def _get():
        async with client.app.state.session_factory() as s:
            return list((await s.execute(select(Message).where(Message.conversation_id == uuid.UUID(conv_id))
                                         .order_by(Message.created_at))).scalars())
    return client.portal.call(_get)


# ───────────────────────── asosiy oqim ─────────────────────────

def test_answer_streams_word_by_word(chat):
    c, h, conv_id, _ = chat
    status, events = send(c, h, conv_id, "Barglarda qora dog'lar bor")
    assert status == 200
    names = [e for e, _ in events]
    assert names[0] == "start" and names[-1] == "done"
    assert names.count("delta") == len(REPLY.split(" "))                    # har so'z alohida keldi
    assert "".join(d["text"] for e, d in events if e == "delta") == REPLY
    done = events[-1][1]
    assert done["provider"] == "groq" and done["output_tokens"] is not None and done["latency_ms"] >= 0


def test_question_and_answer_are_saved(chat):
    c, h, conv_id, _ = chat
    _, events = send(c, h, conv_id, "  Barglarda qora dog'lar bor  ")
    question, answer = db_messages(c, conv_id)
    assert (question.role, question.content, question.status) == ("user", "Barglarda qora dog'lar bor", "complete")
    assert (answer.role, answer.content, answer.status) == ("assistant", REPLY, "complete")
    assert (answer.provider, answer.model) == ("groq", "groq-model")
    assert answer.input_tokens and answer.output_tokens and answer.latency_ms is not None
    assert events[0][1] == {"user_message_id": str(question.id), "assistant_message_id": str(answer.id)}


def test_history_is_visible_in_conversation(chat):
    c, h, conv_id, _ = chat
    send(c, h, conv_id, "Salom")
    items = c.get(f"{URL}/{conv_id}", headers=h).json()["messages"]["items"]
    assert [(m["role"], m["content"]) for m in items] == [("user", "Salom"), ("assistant", REPLY)]


# ───────────────────────── nom ─────────────────────────

def test_first_question_becomes_title(chat):
    c, h, conv_id, _ = chat
    send(c, h, conv_id, "Pomidor barglari sarg'ayib ketyapti, nima qilsam bo'ladi? Issiqxonada o'stiryapman.")
    title = c.get(f"{URL}/{conv_id}", headers=h).json()["title"]
    assert title == "Pomidor barglari sarg'ayib ketyapti, nima qilsam bo'ladi…"
    assert len(title) <= 61


def test_title_is_not_overwritten(chat):
    c, h, conv_id, _ = chat
    c.patch(f"{URL}/{conv_id}", headers=h, json={"title": "Mening nomim"})
    send(c, h, conv_id, "Birinchi savol")
    assert c.get(f"{URL}/{conv_id}", headers=h).json()["title"] == "Mening nomim"


def test_conversation_moves_to_top(chat):
    c, h, conv_id, _ = chat
    other = c.post(URL, headers=h, json={"title": "Keyin yaratilgan"}).json()
    assert c.get(URL, headers=h).json()["items"][0]["id"] == other["id"]
    send(c, h, conv_id, "Salom")
    assert c.get(URL, headers=h).json()["items"][0]["id"] == conv_id       # oxirgi yozilgan — tepada


# ───────────────────────── LLM'ga nima ketadi ─────────────────────────

def test_llm_gets_system_prompt_history_and_question(chat):
    c, h, conv_id, fake = chat
    send(c, h, conv_id, "Birinchi savol")
    send(c, h, conv_id, "Ikkinchi savol")
    sent = fake.calls[-1]
    assert sent[0].role == "system" and sent[0].content.startswith(SYSTEM_PROMPT)
    assert [(m.role, m.content) for m in sent[1:]] == [
        ("user", "Birinchi savol"), ("assistant", REPLY), ("user", "Ikkinchi savol")]


def test_failed_answers_are_not_in_history(chat):
    c, h, conv_id, fake = chat
    fake.fail, fake.fail_times = LLMRateLimited("429"), 1
    send(c, h, conv_id, "Birinchi")                                         # javob — xato
    send(c, h, conv_id, "Ikkinchi")
    roles = [(m.role, m.content) for m in fake.calls[-1][1:]]
    assert roles == [("user", "Birinchi"), ("user", "Ikkinchi")]            # xato javob tarixga kirmadi


def test_agronomist_answer_goes_to_llm_as_assistant(chat):
    c, h, conv_id, fake = chat

    async def _add():
        async with c.app.state.session_factory() as s:
            s.add(Message(conversation_id=uuid.UUID(conv_id), role="agronomist", content="Bu septorioz."))
            await s.commit()
    c.portal.call(_add)
    send(c, h, conv_id, "Unga nima sepay?")
    assert ("assistant", "Agronom javobi: Bu septorioz.") in [(m.role, m.content) for m in fake.calls[-1]]


def test_prompt_has_the_rules():
    """Kelishilgan qoidalar promptda bor (kimdir tasodifan o'chirib qo'ymasin)."""
    assert "faqat ekinlar va agronomiya bo'yicha yordam bera olaman" in SYSTEM_PROMPT
    assert "DOZASINI" in SYSTEM_PROMPT and "o'zbek tilida" in SYSTEM_PROMPT
    assert "oqqanot" in SYSTEM_PROMPT and "shira" in SYSTEM_PROMPT        # sinovda adashgan atamalar


def test_prompt_forbids_merging_steps():
    """v3 sinovida: "fungitsid" + "ildiz ostiga sug'oring" qo'shilib, "fungitsidni sug'oring" chiqdi."""
    assert "MA'NOSINI O'ZGARTIRMASDAN" in SYSTEM_PROMPT
    assert "preparatga tegishli emas" in SYSTEM_PROMPT


def test_prompt_has_no_english_examples():
    """v1 da "fitoftoroz (late blight)" namunasi bor edi — model inglizchani javobga ko'chirdi."""
    for word in ["late blight", "early blight", "whitefly", "aphid", "spider mite", "ladybird"]:
        assert word not in SYSTEM_PROMPT


# ───────────────────────── xatolar ─────────────────────────

@pytest.mark.parametrize("error,code", [(LLMRateLimited("429"), "rate_limited"), (LLMOverloaded("503"), "overloaded")])
def test_llm_error_is_shown_and_saved(chat, error, code):
    c, h, conv_id, fake = chat
    fake.fail = error
    status, events = send(c, h, conv_id, "Salom")
    assert status == 200
    assert [e for e, _ in events] == ["start", "error"]
    assert events[-1][1]["code"] == code
    assert "qayta urinib" in events[-1][1]["message"]                       # o'zbekcha, tushunarli
    _, answer = db_messages(c, conv_id)
    assert (answer.status, answer.error_code) == ("failed", code)


def test_interrupted_answer_keeps_partial_text(chat):
    c, h, conv_id, fake = chat
    fake.fail, fake.fail_after_chunks = LLMInterrupted("uzildi"), 2
    _, events = send(c, h, conv_id, "Salom")
    assert [e for e, _ in events] == ["start", "delta", "delta", "error"]
    _, answer = db_messages(c, conv_id)
    assert (answer.content, answer.status, answer.error_code) == ("Bu fitoftoroz", "failed", "interrupted")


def test_llm_not_configured(chat):
    c, h, conv_id, _ = chat
    c.app.state.llm = FallbackLLM([])
    status, [(kind, body)] = send(c, h, conv_id, "Salom")
    assert (status, kind, body["code"]) == (503, "json", "llm_not_configured")
    assert db_messages(c, conv_id) == []                                    # hech narsa saqlanmadi


@pytest.mark.parametrize("text,code", [("   ", "empty_message"), ("x" * 2001, "message_too_long")])
def test_bad_content(chat, text, code):
    c, h, conv_id, _ = chat
    status, [(_, body)] = send(c, h, conv_id, text)
    assert (status, body["code"]) == (422, code)


def test_cannot_write_to_someone_elses_conversation(chat):
    c, _, conv_id, fake = chat
    vali = login(c, "vali")
    status, [(_, body)] = send(c, vali, conv_id, "Salom")
    assert (status, body["code"]) == (404, "not_found")
    assert fake.calls == []                                                 # LLM'ga hech narsa ketmadi


def test_needs_login(chat):
    c, _, conv_id, _ = chat
    assert c.post(f"{URL}/{conv_id}/messages", json={"content": "Salom"}).status_code == 401


# ───────────────────────── mijoz o'rtada chiqib ketsa ─────────────────────────

@pytest.mark.anyio
async def test_client_leaving_midway_saves_partial_as_failed(engine):
    """Sahifa yopildi → oqim to'xtatildi. Javob "streaming" holatida osilib qolmasligi kerak."""
    from app.chat.messaging import MessageService
    from app.db.models import User
    from app.db.session import make_session_factory
    from app.repositories.conversation_repo import ConversationRepository

    factory = make_session_factory(engine)
    async with factory() as s:
        user = User(username="ali", password_hash="h")
        s.add(user)
        await s.commit()
        conv = Conversation(user_id=user.id, title="t")
        s.add(conv)
        await s.commit()
        service = MessageService(FallbackLLM([FakeLLM(REPLY)]), factory, 100)
        stream = await service.start(ConversationRepository(s), user, conv.id, "Salom")
        await stream.__anext__()                                           # start
        await stream.__anext__()                                           # birinchi so'z
        await stream.aclose()                                              # mijoz chiqib ketdi

    async with factory() as s:
        answer = (await s.execute(select(Message).where(Message.role == "assistant"))).scalar_one()
    assert (answer.status, answer.error_code, answer.content) == ("failed", "client_disconnected", "Bu")



# ───────────────────────── bilim bazasi (RAG) ─────────────────────────

@pytest.fixture
def rag_chat(make_client):
    with make_client() as client:
        h = login(client, "ali")
        fake = FakeLLM(REPLY, "groq")
        client.app.state.llm = FallbackLLM([fake], retry_delay=0)
        conv = client.post(URL, headers=h, json={}).json()
        yield client, h, conv["id"], fake


def test_relevant_card_goes_to_llm(rag_chat):
    c, h, conv_id, fake = rag_chat
    _, events = send(c, h, conv_id, "Barglarda katta qo'ng'ir dog'lar, orqasida oq g'ubor bor")
    system = fake.calls[-1][0].content
    assert "BILIM BAZASI (agronom tekshirgan" in system
    assert "### Fitoftoroz" in system
    assert "Ridomil Gold" in system                                        # preparat — kartochkadan
    assert "Phytophthora" not in system and "late blight" not in system.lower()   # ilmiy/inglizcha nom yo'q
    # Bakterial dog'lanish bilan deyarli teng ball oladi — ikkalasi ham LLM'ga boradi (prompt: farqini ayt)
    assert {"id": "tomato_late_blight", "name": "Fitoftoroz (kech fitoftoroz)"} in events[-1][1]["sources"]


def test_general_question_gets_no_card(rag_chat):
    c, h, conv_id, fake = rag_chat
    _, events = send(c, h, conv_id, "Pomidorni qachon ekish kerak?")
    system = fake.calls[-1][0].content
    assert "mos tekshirilgan kartochka topilmadi" in system
    assert "aniq preparat (savdo nomi) aytma" in system
    assert events[-1][1]["sources"] == []


def test_follow_up_question_finds_card_from_history(rag_chat):
    """ "Unga qaysi dori sepay?" — kasallik nomi yo'q, lekin oldingi savoldan topiladi."""
    c, h, conv_id, fake = rag_chat
    send(c, h, conv_id, "bargda o'rgimchak to'ri, mayda nuqtalar, barglar quriyapti")
    _, events = send(c, h, conv_id, "Unga qaysi dori sepay?")
    assert "### O'rgimchakkana" in fake.calls[-1][0].content
    assert events[-1][1]["sources"][0]["id"] == "tomato_spider_mites"


def test_cyrillic_question_finds_card(rag_chat):
    c, h, conv_id, _ = rag_chat
    _, events = send(c, h, conv_id, "Помидор баргларида ўргимчак тўри бор")
    assert events[-1][1]["sources"][0]["id"] == "tomato_spider_mites"


def test_draft_cards_are_not_used_for_customers(make_client, tmp_path):
    """Tasdiqlanmagan (draft) kartochka chatda ham ishlatilmaydi."""
    from tests.helpers.knowledge import draft_copy
    with make_client(knowledge_dir=str(draft_copy(tmp_path))) as c:
        h = login(c, "ali")
        fake = FakeLLM(REPLY, "groq")
        c.app.state.llm = FallbackLLM([fake], retry_delay=0)
        conv_id = c.post(URL, headers=h, json={}).json()["id"]
        _, events = send(c, h, conv_id, "Barglarda katta qo'ng'ir dog'lar, orqasida oq g'ubor bor")
    assert events[-1][1]["sources"] == []
    assert "Ridomil" not in fake.calls[-1][0].content


def test_approved_cards_are_used_by_default(chat):
    """Haqiqiy kartochkalar tasdiqlangan — serverdagi sukut sozlamada ham RAG ishlaydi."""
    c, h, conv_id, fake = chat
    _, events = send(c, h, conv_id, "bargda o'rgimchak to'ri, mayda nuqtalar, barglar quriyapti")
    assert events[-1][1]["sources"][0]["id"] == "tomato_spider_mites"
