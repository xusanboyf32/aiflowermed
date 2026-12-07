"""
Savol nimani so'rayapti: dori nomlarimi, dozami — va dozalardan qaysi QISMI kerak.
"""

import pytest

from app.chat.intents import asks_doses, asks_treatment, pick_doses
from app.chat.messaging import plan_answer
from app.chat.prompt import DOSES_LATER, DOSES_UNKNOWN, PRODUCTS_LATER, PRODUCTS_NOW
from app.knowledge.cards import KnowledgeBase

KB = KnowledgeBase.load("knowledge/diseases")
LATE_BLIGHT = KB.cards["tomato_late_blight"]


def names(doses) -> list[str]:
    return [d.product for d in doses]


@pytest.mark.parametrize("question", ["qanday davolayman", "nima sepsam bo'ladi", "Фитофторозга нима сепай?",
                                      "endi nima qilay", "qaysi preparat yaxshi", "qaysi dori kerak",
                                      "dorini qayerdan olaman"])
def test_treatment_but_not_doses(question):
    assert asks_treatment(question) and not asks_doses(question)


@pytest.mark.parametrize("question", ["10 litrga necha gramm", "dozasi qancha", "qande foydalanaman",
                                      "qanday ishlataman", "qaysi doridan qancha qoʻshay", "Ридомилни қанча солай?",
                                      "eritmani qanday tayyorlayman", "necha kunda takrorlayman"])
def test_doses_questions(question):
    assert asks_doses(question) and asks_treatment(question)


@pytest.mark.parametrize("question", ["septorioz nima", "sug'orish qachon", "pomidorni qachon ekaman",
                                      "barglarda qora dog'lar bor", "kasallik nomi nima",
                                      "qancha vaqtda pishadi", "bu kasallik qanday tarqaladi?"])
def test_neither(question):
    assert not asks_treatment(question) and not asks_doses(question)


def test_all_doses_when_no_product_named():
    assert names(pick_doses(LATE_BLIGHT, "qanday ishlataman")) == [
        "Ridomil Gold MZ", "Akrobat MC", "Kurzat R", "Xom", "Bordo suyuqligi (1%)"]


@pytest.mark.parametrize(("question", "expected"), [
    ("Ridomilni qanday ishlataman", ["Ridomil Gold MZ"]),
    ("Ридомил дозаси", ["Ridomil Gold MZ"]),
    ("akrobat va kurzat dozasi", ["Akrobat MC", "Kurzat R"]),
    ("Xomni necha gramm solay", ["Xom"]),
])
def test_only_named_products(question, expected):
    assert names(pick_doses(LATE_BLIGHT, question)) == expected


def test_raw_tomato_is_not_the_product_xom():
    """"xom pomidor" — pishmagan pomidor, "Xom" preparati emas."""
    assert len(pick_doses(LATE_BLIGHT, "xom pomidorga dozasi qancha kerak")) > 1


def test_greenhouse_filter():
    assert names(pick_doses(LATE_BLIGHT, "issiqxonada qancha solaman")) == ["Xom"]
    assert "Xom" not in names(pick_doses(LATE_BLIGHT, "ochiq dalada qanday ishlataman"))


def test_warning_only_entry_shown_only_when_named():
    card = KB.cards["tomato_early_blight"]
    bravo = [d for d in card.doses if d.product == "Bravo"]
    assert bravo and bravo[0].per_10l is None and bravo[0].per_sotix is None
    assert "Bravo" not in names(pick_doses(card, "qanday ishlataman"))
    assert names(pick_doses(card, "Bravo dozasi qancha")) == ["Bravo"]     # ogohlantirishi bilan


def test_plan_photo_without_question():
    doses, guidance = plan_answer(LATE_BLIGHT, "")
    assert doses == [] and guidance == (PRODUCTS_LATER, DOSES_LATER)


def test_plan_which_medicine():
    doses, guidance = plan_answer(LATE_BLIGHT, "qaysi dori kerak")
    assert doses == [] and guidance == (PRODUCTS_NOW, DOSES_LATER)


def test_plan_how_to_use():
    doses, guidance = plan_answer(LATE_BLIGHT, "Ridomilni qanday ishlataman")
    assert names(doses) == ["Ridomil Gold MZ"]
    assert guidance[0] == PRODUCTS_NOW and "Ridomil Gold MZ" in guidance[1] and "25 g" not in guidance[1]


def test_plan_unknown_disease_never_shows_doses():
    assert plan_answer(None, "dozasi qancha") == ([], (PRODUCTS_NOW, DOSES_UNKNOWN))


# ───────────────────────── LLM'ga preparatlar qanday beriladi ─────────────────────────

def test_products_one_line_each_without_numbers():
    """Nom + modda bitta qatorda: LLM ularni noto'g'ri juftlay olmaydi; raqam yo'q; usuli — purkash."""
    from app.chat.prompt import SPRAYED, products_context
    lines = products_context(LATE_BLIGHT)
    assert lines[0].startswith("Ridomil Gold MZ — metalaksil-M + mankotseb; ochiq dala")
    text = "\n".join(lines)
    assert SPRAYED in text and "25 g" not in text and "sug'or" not in text


def test_warning_only_product_is_marked_not_recommended():
    from app.chat.prompt import products_context
    lines = products_context(KB.cards["tomato_early_blight"])
    assert not any(line.startswith("Bravo") for line in lines)
    assert any(line.startswith("TAVSIYA QILMA: Bravo") for line in lines)
