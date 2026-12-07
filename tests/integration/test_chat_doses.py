"""
Chatda dori va dozalar — suhbat kabi, bosqichma-bosqich:
    rasm                    → tashxis, dori nomi ham, doza ham yo'q
    "qaysi dori kerak?"     → AI preparat nomlarini aytadi (raqamsiz), doza kartochkasi yo'q
    "qanday ishlataman?"    → javob ostida rasmiy dozalar KARTOCHKASI (matnga qo'shilmaydi, alohida saqlanadi)
LLM hech qachon doza raqamini ko'rmaydi: na kartochkada, na suhbat tarixida.
"""

from app.chat.prompt import (
    DOSES_LATER,
    DOSES_UNKNOWN,
    PRODUCTS_LATER,
    PRODUCTS_NOW,
)
from app.db.models import Message
from app.knowledge.cards import DOSES_TITLE
from app.llm.base import LLMOverloaded
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from tests.integration.test_chat_images import (
    REPLY,
    db,
    jpg,
    messages,
    prepare,
    send_photo,
    send_text,
    sick_leaf,
)

URL = "/api/v1/conversations"


def text_of(events) -> str:
    return "".join(d["text"] for e, d in events if e == "delta")


def done(events) -> dict:
    assert events[-1][0] == "done"
    return events[-1][1]


def products(events) -> list[str]:
    return [d["product"] for d in done(events)["doses"]]


def system_of(fake) -> str:
    return fake.calls[-1][0].content


def test_photo_alone_has_no_medicine_and_no_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()))
    assert text_of(events) == REPLY and done(events)["doses"] == []
    system = system_of(fake)
    assert PRODUCTS_LATER in system and DOSES_LATER in system
    assert messages(client, conv_id)[-1].doses is None


def test_photo_answer_has_no_confidence_percent(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    system = system_of(fake)
    assert "Bizning rasm modeli natijasi: Fitoftoroz" in system
    assert "%" not in system.split("RASM TAHLILI")[1].split("BILIM BAZASI")[0]


def test_which_medicine_names_products_without_doses(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "qaysi dori kerak?")
    assert text_of(events) == REPLY and done(events)["doses"] == []
    system = system_of(fake)
    assert PRODUCTS_NOW in system and DOSES_LATER in system and "Ridomil Gold MZ" in system


def test_how_to_use_shows_dose_card_separately(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "qanday foydalanaman?")
    assert text_of(events) == REPLY                                  # matnga hech narsa yopishtirilmaydi
    assert products(events) == ["Ridomil Gold MZ", "Akrobat MC", "Kurzat R", "Xom", "Bordo suyuqligi (1%)"]
    ridomil = done(events)["doses"][0]
    assert ridomil["per_sotix"] == "25 g" and ridomil["source"].startswith("https://")

    answer = messages(client, conv_id)[-1]
    assert answer.content == REPLY and [d["product"] for d in answer.doses] == products(events)
    detail = client.get(f"{URL}/{conv_id}", headers=h).json()       # sahifa qayta ochilganda ham kartochka bor
    assert detail["messages"]["items"][-1]["doses"][0]["product"] == "Ridomil Gold MZ"


def test_named_product_shows_only_that_dose(client):
    h, conv_id, _ = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    _, events = send_text(client, h, conv_id, "Ridomilni qancha solay?")
    assert products(events) == ["Ridomil Gold MZ"]


def test_llm_never_sees_dose_numbers_even_in_history(client):
    h, conv_id, fake = prepare(client)
    send_photo(client, h, conv_id, jpg(sick_leaf()))
    send_text(client, h, conv_id, "qanday ishlataman?")
    send_text(client, h, conv_id, "yana nimalarga e'tibor beray?")
    everything = "\n".join(m.content for m in fake.calls[-1])
    assert "Ridomil Gold MZ" in everything                           # nomi bor
    assert "25 g" not in everything and "2,5 kg" not in everything
    assert "[Javob ostida dozalar kartochkasi ko'rsatildi: Ridomil Gold MZ" in everything


def test_old_answers_with_doses_in_text_are_cleaned_for_llm(client):
    """Avvalgi versiyada dozalar matn ichida saqlangan: tarixdan LLM'ga o'tmasin."""
    h, conv_id, fake = prepare(client)
    send_text(client, h, conv_id, "salom")
    old = messages(client, conv_id)[-1]

    async def legacy(s):
        msg = await s.get(Message, old.id)
        msg.content = f"Eski javob.\n\n{DOSES_TITLE}\n• Ridomil Gold MZ — 1 sotixga 25 g."
        await s.commit()
    db(client, legacy)
    send_text(client, h, conv_id, "rahmat")
    everything = "\n".join(m.content for m in fake.calls[-1])
    assert "Eski javob." in everything and "25 g" not in everything


def test_caption_asking_doses_shows_them_with_photo(client):
    h, conv_id, _ = prepare(client)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()), content="Akrobat qanday ishlatiladi?")
    assert products(events) == ["Akrobat MC"]


def test_healthy_photo_never_has_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_photo(client, h, conv_id, content="dozasi qancha?")
    assert done(events)["doses"] == [] and DOSES_UNKNOWN in system_of(fake)


def test_pending_photo_has_no_doses(make_client):
    with make_client(min_confidence=0.9999) as c:
        h, conv_id, _ = prepare(c)
        _, events = send_photo(c, h, conv_id, jpg(sick_leaf()), content="dozasi qancha?")
        assert done(events)["doses"] == []                           # model ishonmadi — doza yo'q


def test_general_question_has_no_doses(client):
    h, conv_id, fake = prepare(client)
    _, events = send_text(client, h, conv_id, "Pomidorni qachon ekish kerak?")
    assert done(events)["doses"] == [] and PRODUCTS_LATER in system_of(fake)


def test_ambiguous_question_gets_no_doses(client):
    """Ikki kartochka mos kelsa — qaysi kasallik ekani noma'lum: noto'g'ri dozani bermaymiz."""
    search = client.app.state.card_search
    question = next(q for q in ["Barglarda qora dog'lar bor, qaysi doridan qancha sepay?",
                                "Barglarda qo'ng'ir dog'lar, dozasi qancha?",
                                "Bargda dog'lar paydo bo'ldi, qanday ishlataman?"]
                    if len(search.search(q)) >= 2)
    h, conv_id, fake = prepare(client)
    _, events = send_text(client, h, conv_id, question)
    assert done(events)["doses"] == [] and DOSES_UNKNOWN in system_of(fake)


def test_single_card_question_gets_doses(client):
    search = client.app.state.card_search
    question = "O'rgimchakkanaga qarshi dorining dozasi qancha?"
    hits = search.search(question)
    assert [h.card.id for h in hits] == ["tomato_spider_mites"]
    h, conv_id, _ = prepare(client)
    _, events = send_text(client, h, conv_id, question)
    assert products(events) == [d.product for d in hits[0].card.doses if d.per_10l or d.per_sotix]


def test_llm_error_saves_no_doses(client):
    h, conv_id, _ = prepare(client)
    client.app.state.llm = FallbackLLM([FakeLLM(fail=LLMOverloaded("503"), name="groq")], retry_delay=0)
    _, events = send_photo(client, h, conv_id, jpg(sick_leaf()), content="dozasi qancha?")
    assert events[-1][0] == "error" and messages(client, conv_id)[-1].doses is None
