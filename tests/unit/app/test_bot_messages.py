"""Bot matnlari: agronomga boradigan xabar va undan ID'ni qayta o'qish."""

import uuid
from datetime import datetime, timezone

import pytest

pytest.importorskip("aiogram")
from app.bot.handlers import label_keyboard  # noqa: E402
from app.bot.messages import parse_diagnosis_id, review_request_text  # noqa: E402
from app.db.models import Diagnosis, DiagnosisImage  # noqa: E402
from app.domain.labels import LABEL_IDS, UNDETERMINED, UNKNOWN_DISEASE  # noqa: E402


def diagnosis() -> Diagnosis:
    d = Diagnosis(
        id=uuid.uuid4(), status="pending_review", model_name="tomato_leaf_v1",
        predicted_class="tomato_late_blight", confidence=0.45,
        top=[{"disease_id": "tomato_late_blight", "probability": 0.45},
             {"disease_id": "tomato_early_blight", "probability": 0.38}],
        review_reasons=["low_confidence"],
        created_at=datetime(2026, 12, 3, 10, 17, tzinfo=timezone.utc),
    )
    d.images = [DiagnosisImage(position=0, storage_path="x", predicted_class="a", confidence=0.4,
                               quality={})]
    return d


def test_request_text_contains_everything_the_agronomist_needs():
    d = diagnosis()
    text = review_request_text(d)
    assert str(d.id) in text
    assert "Fitoftoroz (kech fitoftoroz) — 45%" in text
    assert "Alternarioz (erta fitoftoroz) — 38%" in text
    assert "ishonch past" in text
    assert "15:17" in text                          # Toshkent vaqti (UTC+5)
    assert "Reply" in text


def test_id_roundtrip():
    """Bot yozgan xabardan ID'ni aynan qaytarib o'qiy olishi kerak — javob shu orqali bog'lanadi."""
    d = diagnosis()
    assert parse_diagnosis_id(review_request_text(d)) == d.id


@pytest.mark.parametrize("text", [None, "", "salom", "🆔 bu-uuid-emas", "🆔 12345"])
def test_parse_returns_none_for_other_messages(text):
    assert parse_diagnosis_id(text) is None


def test_label_keyboard_has_all_labels_and_fits_telegram_limits():
    buttons = [b for row in label_keyboard().inline_keyboard for b in row]
    assert len(buttons) == len(LABEL_IDS) == 12
    assert all(len(b.callback_data.encode()) <= 64 for b in buttons)   # Telegram cheklovi
    assert {UNKNOWN_DISEASE, UNDETERMINED} <= set(LABEL_IDS)
