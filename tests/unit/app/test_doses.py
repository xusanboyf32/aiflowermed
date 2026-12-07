"""
Dozalar: kartochkalardagi ma'lumot to'liq va to'g'ri shakldami, matn qanday chiqadi.

Bu testlar MA'LUMOTni ham qo'riqlaydi: kimdir kartochkaga manbasiz doza yoki iste'mol pomidoriga
ruxsat etilmagan preparat (Bravo) qo'shsa — CI qizil bo'ladi.
"""

import pytest
from pydantic import ValidationError

from app.chat.messaging import wants_treatment
from app.i18n.localize import Script, converter, localize_card, protected_terms
from app.knowledge.cards import DOSES_TITLE, Dose, KnowledgeBase, dose_text, doses_block, render_text

KB = KnowledgeBase.load("knowledge/diseases")
NO_CHEMISTRY = {"tomato_healthy", "tomato_mosaic_virus"}       # sog'lom / virus — dori yo'q


def dose(**kw) -> Dose:
    base = dict(product="Test", active="modda", where="ochiq dala", target="fitoftoroz",
                per_sotix="25 g", source="https://example.org/yorliq")
    return Dose(**(base | kw))


# ───────────────────────── ma'lumot ─────────────────────────

@pytest.mark.parametrize("card_id", sorted(set(KB.cards) - NO_CHEMISTRY))
def test_every_disease_with_chemistry_has_doses(card_id):
    assert KB.cards[card_id].doses, f"{card_id}: dozalar yo'q"


@pytest.mark.parametrize("card_id", sorted(NO_CHEMISTRY))
def test_no_doses_where_no_chemistry(card_id):
    assert KB.cards[card_id].doses == []


def test_every_product_example_has_a_dose():
    """Kartochkada "masalan: X" deb yozilgan har bir preparatning rasmiy me'yori bor."""
    for card in KB.cards.values():
        names = [d.product for d in card.doses]
        for t in card.treatment:
            for product in t.product_examples:
                assert any(n.startswith(product) for n in names), f"{card.id}: {product} — doza yo'q"


def test_every_dose_has_https_source():
    for card in KB.cards.values():
        for d in card.doses:
            assert d.source.startswith("https://"), f"{card.id}: {d.product}"


def test_bravo_is_never_recommended_for_food_tomato():
    """Bravo RF ro'yxatida faqat urug'lik pomidor uchun — "misol" ro'yxatida bo'lmasin, faqat ogohlantirish."""
    for card in KB.cards.values():
        assert all("Bravo" not in t.product_examples for t in card.treatment), card.id
        for d in card.doses:
            if d.product == "Bravo":
                assert d.per_10l is None and d.per_sotix is None and "ishlatmang" in d.warning


def test_total_doses():
    assert sum(len(c.doses) for c in KB.cards.values()) == 29


# ───────────────────────── model qoidalari ─────────────────────────

def test_dose_needs_amount_or_warning():
    with pytest.raises(ValidationError):
        dose(per_sotix=None)
    assert dose(per_sotix=None, warning="Ishlatmang").warning


def test_source_must_be_https():
    with pytest.raises(ValidationError):
        dose(source="http://example.org")


def test_where_is_limited():
    with pytest.raises(ValidationError):
        dose(where="bog'")


# ───────────────────────── matn ─────────────────────────

def test_dose_text_full():
    text = dose_text(dose(per_10l="40 g", water="10 litr", per_ha="2,5 kg", interval="7–10 kunda",
                          max_treatments=3, waiting_days=10))
    assert text.startswith("• Test (modda) — fitoftoroz uchun, ochiq dala: 10 litr suvga 40 g;")
    assert "1 sotixga (100 m²) 25 g, 10 litr eritma (gektariga 2,5 kg)" in text
    assert "Takrorlash: 7–10 kunda" in text and "ko'pi bilan 3 marta" in text
    assert "hosilni 10 kundan oldin yig'mang" in text


def test_unknown_waiting_period_points_to_label():
    assert "Kutish muddatini (hosil yig'ishgacha) qadoq yorlig'idan o'qing" in dose_text(dose())


def test_block_and_card_page_show_doses():
    card = KB.cards["tomato_late_blight"]
    block = doses_block(card)
    assert block.startswith(DOSES_TITLE) and "Ridomil Gold MZ" in block and "25 g" in block
    assert block in render_text(card)                              # sayt/Telegram sahifasida ham
    assert doses_block(KB.cards["tomato_healthy"]) is None


def test_cyrillic_keeps_product_names():
    card = KB.cards["tomato_late_blight"]
    cyr = localize_card(card, converter(Script.CYRL, protected_terms(card)))
    d = cyr.doses[0]
    assert d.product == "Ridomil Gold MZ"                           # savdo nomi o'zgarmaydi
    assert d.target == "фитофтороз, алтернариоз"
    assert d.source == card.doses[0].source


# ───────────────────────── savol davolash haqidami ─────────────────────────

@pytest.mark.parametrize("question", ["qanday davolayman", "nima sepsam bo'ladi", "Фитофторозга нима сепай?",
                                      "10 litrga necha gramm", "endi nima qilay", "qaysi preparat yaxshi"])
def test_treatment_questions(question):
    assert wants_treatment(question)


@pytest.mark.parametrize("question", ["septorioz nima", "sug'orish qachon", "pomidorni qachon ekaman",
                                      "barglarda qora dog'lar bor"])
def test_not_treatment_questions(question):
    assert not wants_treatment(question)
