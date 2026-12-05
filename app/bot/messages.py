"""
Bot matnlari va ularni o'qish — Telegram'ga bog'liq emas, oddiy funksiyalar (oson test qilinadi).
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone

from app.db.models import Diagnosis
from app.domain.diseases import disease_name

TASHKENT = timezone(timedelta(hours=5))
ID_PREFIX = "🆔 "
_ID_RE = re.compile(r"🆔\s*(?:<code>)?([0-9a-fA-F-]{36})")   # Telegram javobida teglar olib tashlanadi

REASONS_UZ = {
    "low_confidence": "model ikkilanyapti (ishonch past)",
    "images_disagree": "rasmlar har xil kasallik ko'rsatyapti",
}


def review_request_text(d: Diagnosis) -> str:
    """Agronomga boradigan xabar. 🆔 qatori MUHIM — javob shu orqali tashxisga bog'lanadi."""
    when = d.created_at.astimezone(TASHKENT) if d.created_at.tzinfo else d.created_at
    lines = [
        "🌿 <b>Yangi so'rov — agronom kerak</b>",
        f"{ID_PREFIX}<code>{d.id}</code>",
        f"🕒 {when:%Y-%m-%d %H:%M} · 📷 {len(d.images)} ta rasm",
        "",
        "🤖 <b>Model taxmini:</b>",
    ]
    for i, t in enumerate(d.top, 1):
        lines.append(f"  {i}. {disease_name(t['disease_id'])} — {t['probability'] * 100:.0f}%")
    if d.review_reasons:
        lines.append("")
        lines.append("⚠️ Sabab: " + "; ".join(REASONS_UZ.get(r, r) for r in d.review_reasons))
    lines += ["", "✍️ Tashxisni yozish uchun <b>shu xabarga javob (Reply)</b> qiling."]
    return "\n".join(lines)


def parse_diagnosis_id(text: str | None) -> uuid.UUID | None:
    """Botning o'z xabaridan tashxis ID'sini topadi. Topilmasa — None."""
    if not text:
        return None
    m = _ID_RE.search(text)
    if not m:
        return None
    try:
        return uuid.UUID(m.group(1))
    except ValueError:
        return None


def format_local(dt: datetime) -> str:
    return dt.astimezone(TASHKENT).strftime("%Y-%m-%d %H:%M")
