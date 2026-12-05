"""
Bot oqimi (holat mashinasi) — Telegram'siz tekshiriladi.

Har bir test agronomning botdagi bitta "yo'li": qaysi tugmani bossa, qaysi qadamga o'tadi.
"""

import pytest

from app.bot.draft import DraftError, ReviewDraft, Step
from app.domain.labels import NOT_TOMATO_LEAF, UNDETERMINED, UNKNOWN_DISEASE

LB = "tomato_late_blight"
HEALTHY = "tomato_healthy"


def draft(*model_labels) -> ReviewDraft:
    return ReviewDraft("d-id", list(model_labels))


def test_ai_correct_then_skip_note():
    """Eng tez yo'l: ✅ AI to'g'ri → ⏭ → Yuborish (3 bosish)."""
    d = draft(LB, HEALTHY)
    d.accept_ai()
    assert d.labels == [LB, HEALTHY] and d.step == Step.NOTE
    d.skip_note()
    review = d.to_review(reviewer_id=7)
    assert review.image_labels == [LB, HEALTHY]
    assert review.overall == LB
    assert review.note is None and review.reviewer_id == 7


def test_manual_labels_one_by_one_with_note():
    d = draft(LB, LB)
    d.start_manual()
    d.choose(HEALTHY)
    assert d.step == Step.LABEL and d.current_image == 1
    d.choose("tomato_early_blight")
    assert d.step == Step.NOTE
    d.set_text("  Halqali dog'lar aniq ko'rinyapti.  ")
    assert d.step == Step.CONFIRM
    assert d.to_review(1).note == "Halqali dog'lar aniq ko'rinyapti."


def test_rest_fills_remaining_images():
    d = draft(LB, LB, LB)
    d.start_manual()
    d.choose(HEALTHY)
    d.choose_rest()
    assert d.labels == [HEALTHY, HEALTHY, HEALTHY]
    assert d.step == Step.NOTE


def test_rest_needs_first_label():
    d = draft(LB, LB)
    d.start_manual()
    with pytest.raises(DraftError):
        d.choose_rest()


def test_not_leaf_skips_note():
    d = draft(LB)
    d.start_manual()
    d.choose(NOT_TOMATO_LEAF)
    assert d.step == Step.CONFIRM          # izoh so'ralmaydi — mijozga tayyor xabar chiqadi


def test_new_disease_asks_name_description_treatment():
    d = draft(LB)
    d.start_manual()
    d.choose(UNKNOWN_DISEASE)
    assert d.step == Step.NEW_NAME
    d.set_text("Pomidor kuyasi")
    d.set_text("Barg ichida oqish yo'llar, keyin barg quriydi.")
    d.set_text("Feromon tutqichlar va insektitsid.")
    assert d.step == Step.CONFIRM
    review = d.to_review(1)
    assert review.new_disease.name == "Pomidor kuyasi"
    assert review.overall == UNKNOWN_DISEASE


@pytest.mark.parametrize("step_texts", [
    ["Ku"],                                            # nom juda qisqa
    ["Pomidor kuyasi", "qisqa"],                       # tarif juda qisqa
])
def test_new_disease_rejects_short_texts(step_texts):
    d = draft(LB)
    d.start_manual()
    d.choose(UNKNOWN_DISEASE)
    *ok, bad = step_texts
    for t in ok:
        d.set_text(t)
    before = d.step
    with pytest.raises(DraftError):
        d.set_text(bad)
    assert d.step == before                            # xato bo'lsa — o'sha qadamda qoladi


def test_long_note_is_rejected():
    d = draft(LB)
    d.accept_ai()
    with pytest.raises(DraftError, match="juda uzun"):
        d.set_text("x" * 501)
    assert d.step == Step.NOTE


def test_redo_clears_everything():
    d = draft(LB)
    d.start_manual()
    d.choose(UNKNOWN_DISEASE)
    d.set_text("Pomidor kuyasi")
    d.start_manual()
    assert d.labels == [] and d.new_name is None and d.step == Step.LABEL


def test_old_buttons_are_rejected():
    """Eski xabardagi tugma qayta bosilsa — holat buzilmasligi kerak."""
    d = draft(LB)
    d.accept_ai()
    with pytest.raises(DraftError):
        d.accept_ai()
    with pytest.raises(DraftError):
        d.choose(HEALTHY)
    with pytest.raises(DraftError):
        d.to_review(1)


def test_text_when_not_expected():
    d = draft(LB)
    with pytest.raises(DraftError):
        d.set_text("salom")


def test_survives_fsm_storage_roundtrip():
    """Qoralama FSM xotirasida dict ko'rinishida saqlanadi — qayta tiklanganda o'zgarmasligi kerak."""
    d = draft(LB, HEALTHY)
    d.start_manual()
    d.choose(UNDETERMINED)
    restored = ReviewDraft.from_dict(d.to_dict())
    assert restored == d
    assert restored.step == Step.LABEL
