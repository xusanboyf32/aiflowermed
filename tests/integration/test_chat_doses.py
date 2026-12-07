"""
Chatda dozalar: LLM raqam yozmaydi — javob oxiriga tizim kartochkadagi rasmiy dozalarni SO'ZMA-SO'Z qo'shadi.
"""

from app.chat.prompt import DOSES_HIDDEN, DOSES_SHOWN
from app.knowledge.cards import DOSES_TITLE, doses_block
from app.llm.base import LLMOverloaded
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from tests.integration.test_chat_images import (
    REPLY,
    jpg,
    messages,
    prepare,
    send_photo,
    send_text,
    sick_leaf,
)


def late_blight_doses(client) -> str:
    return doses_block(client.app.state.diagnosis_service.knowledge.get("tomato_late_blight"))


def text_of(events) -> str:
    return "".join(d["text"] for e, d in events if e == "delta")


def test_sick_photo_answer_ends_with_official_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()))
    expected = f"{REPLY}\n\n{late_blight_doses(client)}"
    assert text_of(events) == expected                               # mijoz shu matnni ko'radi
    assert messages(client, conv_id)[-1].content == expected         # tarixda ham shunday
    system = fake.calls[-1][0].content
    assert DOSES_SHOWN in system and DOSES_HIDDEN not in system      # LLM "dozalar pastda" deydi, raqam yozmaydi


def test_llm_never_sees_dose_numbers(client):
    """LLM'ga kartochka raqamsiz beriladi: u dozani ko'chirib, buzib yozolmaydi."""
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    system = fake.calls[-1][0].content
    assert "Ridomil Gold MZ" in system                               # preparat nomi bor
    assert "25 g" not in system and "2,5 kg" not in system and DOSES_TITLE not in system


def test_healthy_photo_has_no_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_photo(client, h, conv_id)
    assert text_of(events) == REPLY
    assert DOSES_HIDDEN in fake.calls[-1][0].content


def test_pending_photo_has_no_doses(make_client):
    with make_client(min_confidence=0.9999) as c:
        h, conv_id, _ = prepare(c)
        _, events = send_photo(c, h, conv_id, jpg(sick_leaf()))
        assert text_of(events) == REPLY                              # model ishonmadi — doza yo'q


def test_treatment_follow_up_gets_doses(client):
    h, conv_id, _ = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "qanday davolayman, nima sepay?")
    assert text_of(events).endswith(late_blight_doses(client))


def test_non_treatment_follow_up_has_no_doses(client):
    h, conv_id, _ = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "bu kasallik qanday tarqaladi?")
    assert text_of(events) == REPLY


def test_general_question_has_no_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_text(client, h, conv_id, "Pomidorni qachon ekish kerak?")
    assert text_of(events) == REPLY
    assert DOSES_HIDDEN in fake.calls[-1][0].content


def test_ambiguous_question_gets_no_doses(client):
    """Ikki kartochka mos kelsa — qaysi kasallik ekani noma'lum: noto'g'ri dozani bermaymiz."""
    search = client.app.state.card_search
    question = next(q for q in ["Barglarda qora dog'lar bor, qaysi dori sepay?",
                                "Barglarda qo'ng'ir dog'lar, qanday davolayman?",
                                "Bargda dog'lar paydo bo'ldi, nima sepay?"]
                    if len(search.search(q)) >= 2)
    h, conv_id, _ = prepare(client)
    _, events = send_text(client, h, conv_id, question)
    assert DOSES_TITLE not in text_of(events)


def test_single_card_question_gets_doses(client):
    search = client.app.state.card_search
    question = "O'rgimchakkanaga qarshi qaysi dori sepay?"
    hits = search.search(question)
    assert [h.card.id for h in hits] == ["tomato_spider_mites"]
    h, conv_id, _ = prepare(client)
    _, events = send_text(client, h, conv_id, question)
    assert text_of(events).endswith(doses_block(hits[0].card))


def test_llm_error_adds_no_doses(client):
    h, conv_id, _ = prepare(client)
    client.app.state.llm = FallbackLLM([FakeLLM(fail=LLMOverloaded("503"), name="groq")], retry_delay=0)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()))
    assert events[-1][0] == "error" and DOSES_TITLE not in text_of(events)
