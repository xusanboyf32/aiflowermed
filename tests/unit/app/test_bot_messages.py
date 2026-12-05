"""Bot matnlari va tugmalari: agronomga boradigan xabar, savollar, xulosa."""

import uuid
from datetime import datetime, timezone

import pytest

pytest.importorskip("aiogram")
from app.bot.draft import ReviewDraft, Step  # noqa: E402
from app.bot.keyboards import keyboard_for, label_keyboard, request_keyboard  # noqa: E402
from app.bot.messages import (  # noqa: E402
    ai_answer_label,
    parse_diagnosis_id,
    prompt_text,
    review_request_text,
    summary_text,
)
from app.db.models import Diagnosis, DiagnosisImage  # noqa: E402
from app.domain.labels import LABEL_IDS, NOT_TOMATO_LEAF, UNDETERMINED, UNKNOWN_DISEASE  # noqa: E402


def diagnosis(per_image=("tomato_late_blight",)) -> Diagnosis:
    d = Diagnosis(
        id=uuid.uuid4(), status="pending_review", model_name="tomato_leaf_v1",
        predicted_class="tomato_late_blight", confidence=0.45,
        top=[{"disease_id": "tomato_late_blight", "probability": 0.45},
             {"disease_id": "tomato_early_blight", "probability": 0.38}],
        review_reasons=["low_confidence"],
        created_at=datetime(2026, 12, 3, 10, 17, tzinfo=timezone.utc),
    )
    d.images = [DiagnosisImage(position=i, storage_path="x", predicted_class=c, confidence=0.4,
                               quality={}) for i, c in enumerate(per_image)]
    return d


def buttons(markup):
    return [b for row in markup.inline_keyboard for b in row]


# ───────────── agronomga boradigan so'rov ─────────────

def test_request_text_contains_everything_the_agronomist_needs():
    d = diagnosis()
    text = review_request_text(d)
    assert str(d.id) in text
    assert "Fitoftoroz (kech fitoftoroz) — 45%" in text
    assert "Alternarioz (erta fitoftoroz) — 38%" in text
    assert "ishonch past" in text
    assert "15:17" in text                          # Toshkent vaqti (UTC+5)
    assert "1-rasm" not in text                     # bitta rasm — ro'yxat shart emas


def test_request_text_lists_each_image_when_several():
    text = review_request_text(diagnosis(("tomato_healthy", "tomato_late_blight")))
    assert "1-rasm: Sog'lom barg" in text
    assert "2-rasm: Fitoftoroz" in text


def test_ai_button_shows_most_dangerous_model_guess():
    d = diagnosis(("tomato_healthy", "tomato_late_blight"))
    assert ai_answer_label(d) == "Fitoftoroz (kech fitoftoroz)"


def test_request_keyboard_fits_telegram_limits():
    d = diagnosis()
    bs = buttons(request_keyboard(d.id, ai_answer_label(d)))
    assert [b.callback_data.split(":")[0] for b in bs] == ["ok", "fix"]
    assert all(len(b.callback_data.encode()) <= 64 for b in bs)   # Telegram cheklovi


def test_id_roundtrip():
    d = diagnosis()
    assert parse_diagnosis_id(review_request_text(d)) == d.id


@pytest.mark.parametrize("text", [None, "", "salom", "🆔 bu-uuid-emas", "🆔 12345"])
def test_parse_returns_none_for_other_messages(text):
    assert parse_diagnosis_id(text) is None


# ───────────── belgilar va savollar ─────────────

def test_label_keyboard_has_all_labels():
    bs = buttons(label_keyboard())
    assert len(bs) == len(LABEL_IDS) == 13
    assert {UNKNOWN_DISEASE, NOT_TOMATO_LEAF, UNDETERMINED} <= set(LABEL_IDS)
    assert all(len(b.callback_data.encode()) <= 64 for b in bs)
    assert "rest" not in {b.callback_data for b in bs}
    assert "rest" in {b.callback_data for b in buttons(label_keyboard(with_rest=True))}


def test_second_image_offers_rest_button():
    draft = ReviewDraft("id", ["tomato_healthy", "tomato_late_blight"])
    draft.start_manual()
    assert "rest" not in {b.callback_data for b in buttons(keyboard_for(draft))}
    assert "1-rasm (2 tadan)" in prompt_text(draft)
    draft.choose("tomato_healthy")
    assert "rest" in {b.callback_data for b in buttons(keyboard_for(draft))}
    assert "2-rasm (2 tadan)" in prompt_text(draft)


def test_note_step_has_skip_and_confirm_has_send():
    draft = ReviewDraft("id", ["tomato_late_blight"])
    draft.accept_ai()
    assert draft.step == Step.NOTE
    assert [b.callback_data for b in buttons(keyboard_for(draft))] == ["skip"]
    draft.skip_note()
    assert [b.callback_data for b in buttons(keyboard_for(draft))] == ["send", "redo"]


def test_text_steps_have_no_keyboard():
    draft = ReviewDraft("id", ["tomato_late_blight"])
    draft.start_manual()
    draft.choose(UNKNOWN_DISEASE)
    assert draft.step == Step.NEW_NAME
    assert keyboard_for(draft) is None


def test_summary_shows_each_image_and_overall():
    draft = ReviewDraft("id", ["tomato_healthy", "tomato_late_blight"])
    draft.accept_ai()
    draft.set_text("Pastki barglardan <boshlangan>")
    text = summary_text(draft)
    assert "1-rasm: Sog'lom barg" in text
    assert "Umumiy xulosa: <b>Fitoftoroz" in text
    assert "&lt;boshlangan&gt;" in text             # agronom matni HTML sifatida buzmaydi


def test_router_builds():
    """Handler'lar to'g'ri ro'yxatdan o'tadi (import va filtrlar xatosiz)."""
    from unittest.mock import MagicMock

    from app.bot.handlers import build_router

    router = build_router(MagicMock(), {111})
    assert len(router.message.handlers) == 4            # /start, /pending, /review, matn
    assert len(router.callback_query.handlers) == 3     # boshlash, belgi, yakun
