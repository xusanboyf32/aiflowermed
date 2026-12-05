"""
Kartochkalar testi.

Eng muhimi: model biladigan HAR BIR kasallik uchun kartochka bo'lishi va kartochka to'liq bo'lishi.
Kimdir YAML'da xato qilsa (maydon tushib qolsa, nom adashsa) — CI darhol qizil bo'ladi.
"""

import json
from pathlib import Path

import pytest

from app.domain.diseases import DISEASE_NAMES_UZ
from app.knowledge.cards import DISCLAIMER, DiseaseCard, KnowledgeBase, load_cards, render_text

KNOWLEDGE_DIR = Path("knowledge/diseases")
PASSPORT = Path("models/tomato_leaf_v1.json")


@pytest.fixture(scope="module")
def cards() -> dict[str, DiseaseCard]:
    return load_cards(KNOWLEDGE_DIR)


# ───────────── haqiqiy kartochkalar ─────────────

def test_every_known_disease_has_a_card(cards):
    assert set(DISEASE_NAMES_UZ) <= set(cards), set(DISEASE_NAMES_UZ) - set(cards)


@pytest.mark.skipif(not PASSPORT.exists(), reason="model pasporti yo'q")
def test_every_model_class_has_a_card(cards):
    classes = json.loads(PASSPORT.read_text(encoding="utf-8"))["classes"]
    assert [c for c in classes if c not in cards] == []


def test_names_match_domain_names(cards):
    """Natijadagi nom va kartochkadagi nom bir xil bo'lsin — mijoz chalkashmasin."""
    for disease_id, name in DISEASE_NAMES_UZ.items():
        assert cards[disease_id].name_uz == name


@pytest.mark.parametrize("disease_id", sorted(DISEASE_NAMES_UZ))
def test_disease_cards_are_complete(cards, disease_id):
    card = cards[disease_id]
    if disease_id.endswith("_healthy"):
        return
    assert len(card.signs) >= 2
    assert len(card.check_yourself) >= 1
    assert len(card.act_now) >= 3
    assert card.look_alikes, "o'xshash kasalliklar bilan farqi yozilmagan"
    assert card.treatment, "davolash bo'limi bo'sh"
    assert card.more_photos_request


def test_no_doses_in_cards():
    """Doza (ml/l, g/10 l) yozmaymiz — faqat preparat yorlig'i va agro-do'kon mutaxassisi."""
    import re
    dose = re.compile(r"\d+\s*(ml|g|gr|l)\s*/\s*\d*\s*(l|litr|ga|gektar)", re.I)
    for path in KNOWLEDGE_DIR.glob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        assert not dose.search(text), f"{path.name}: doza topildi: {dose.search(text).group()}"


@pytest.mark.parametrize("disease_id", sorted(DISEASE_NAMES_UZ))
def test_render_has_sections_and_disclaimer(cards, disease_id):
    text = render_text(cards[disease_id], probability=0.86)
    if disease_id.endswith("_healthy"):
        assert text.startswith("✅")
        return
    assert "86%" in text
    assert cards[disease_id].name_uz in text
    for title in ("Nega shunday deb o'ylaymiz", "Hozir nima qilish kerak", "Preparatlar"):
        assert title in text
    assert text.rstrip().endswith(DISCLAIMER)


# ───────────── yuklash va xavfsizlik qoidalari ─────────────

def card_yaml(disease_id="x_disease", status="draft", **extra) -> str:
    data = {
        "id": disease_id, "status": status, "name_uz": "Sinov kasalligi", "kind": "zamburug'",
        "danger": "o'rtacha", "summary": "Bu sinov uchun yozilgan qisqa tavsif matni.",
        "signs": ["dog'"], "check_yourself": ["orqasiga qarang"], "act_now": ["uzib tashlang"],
        **extra,
    }
    return json.dumps(data, ensure_ascii=False)      # JSON — YAML'ning bir turi


def test_broken_card_fails_with_file_name(tmp_path):
    (tmp_path / "x_disease.yaml").write_text(card_yaml(status="maybe"), encoding="utf-8")
    with pytest.raises(ValueError, match="x_disease.yaml"):
        load_cards(tmp_path)


def test_file_name_must_match_id(tmp_path):
    (tmp_path / "other.yaml").write_text(card_yaml(), encoding="utf-8")
    with pytest.raises(ValueError, match="mos emas"):
        load_cards(tmp_path)


def test_drafts_are_hidden_by_default(tmp_path):
    (tmp_path / "x_disease.yaml").write_text(card_yaml(), encoding="utf-8")
    assert KnowledgeBase.load(tmp_path).get("x_disease") is None
    assert KnowledgeBase.load(tmp_path, show_drafts=True).get("x_disease") is not None


def test_approved_cards_are_shown(tmp_path):
    (tmp_path / "x_disease.yaml").write_text(card_yaml(status="approved"), encoding="utf-8")
    kb = KnowledgeBase.load(tmp_path)
    assert kb.get("x_disease").approved
    assert kb.get("unknown") is None
    assert kb.missing(["x_disease", "y"]) == ["y"]


def test_agronomist_note_is_in_text(cards):
    text = render_text(cards["tomato_late_blight"], by_agronomist=True,
                       agronomist_note="Pastki barglarni bugun olib tashlang.")
    assert text.startswith("🌿 Agronom xulosasi")
    assert "Pastki barglarni bugun olib tashlang." in text


# ───────────── lotincha atamalar belgisi (`...`) ─────────────

def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def test_latin_marks_are_closed(cards):
    """`Bemisia tabaci` — ochilgan belgi yopilishi kerak, aks holda matnning yarmi o'girilmay qoladi."""
    for card in cards.values():
        for text in _strings(card.model_dump()):
            assert text.count("`") % 2 == 0, f"{card.id}: yopilmagan ` belgisi: {text!r}"


def test_marked_terms_stay_latin_in_cyrillic(cards):
    from app.i18n.localize import Script, converter, localize_card, protected_terms

    card = cards["tomato_yellow_leaf_curl_virus"]
    cyr = localize_card(card, converter(Script.CYRL, protected_terms(card)))
    lat = localize_card(card, converter(Script.LATN))

    assert "оққаноти (Bemisia tabaci)" in cyr.summary
    assert any("TYLCV ёки Ty белгиси" in x for x in cyr.prevention)
    assert "(Bemisia tabaci)" in lat.summary and "`" not in lat.summary     # lotinda belgi ko'rinmaydi
