"""
Bot matnlari — Telegram'ga bog'liq emas, oddiy funksiyalar (oson test qilinadi).
"""

from __future__ import annotations

import html
import re
import uuid
from datetime import datetime, timedelta, timezone

from app.bot.draft import ReviewDraft, Step
from app.bot.review_flow import MAX_NOTE_LENGTH, SubmitResult
from app.db.models import Diagnosis
from app.domain.diseases import disease_name
from app.domain.labels import label_name, overall_label

TASHKENT = timezone(timedelta(hours=5))
ID_PREFIX = "🆔 "
_ID_RE = re.compile(r"🆔\s*(?:<code>)?([0-9a-fA-F-]{36})")

REASONS_UZ = {
    "low_confidence": "model ikkilanyapti (ishonch past)",
    "images_disagree": "rasmlar har xil kasallik ko'rsatyapti",
}

RESULT_TEXT = {
    SubmitResult.SAVED: "✅ Saqlandi. Mijoz javobni o'z sahifasida ko'radi.",
    SubmitResult.NOT_FOUND: "❌ Bunday so'rov topilmadi.",
    SubmitResult.ALREADY_REVIEWED: "ℹ️ Bu so'rovga allaqachon javob berilgan. Birinchi javob saqlab qolindi.",
    SubmitResult.BAD_LABEL: "❌ Noma'lum belgi.",
    SubmitResult.WRONG_IMAGE_COUNT: "❌ Belgilar soni rasmlar soniga mos emas. Qaytadan boshlang.",
    SubmitResult.NOTE_TOO_LONG: f"❌ Izoh {MAX_NOTE_LENGTH} belgidan uzun.",
    SubmitResult.NEW_DISEASE_REQUIRED: "❌ Yangi kasallik uchun nomi, tarifi va davolash usuli kerak.",
    SubmitResult.NEW_DISEASE_INCOMPLETE: "❌ Yangi kasallik ma'lumoti to'liq emas.",
}


def review_request_text(d: Diagnosis) -> str:
    """Agronomga boradigan xabar. Ostida [✅ AI to'g'ri] va [✏️ Boshqa tashxis] tugmalari bo'ladi."""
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
    if len(d.images) > 1:
        lines += ["", "📷 <b>Har bir rasm:</b>"]
        for im in d.images:
            lines.append(f"  {im.position + 1}-rasm: {disease_name(im.predicted_class)} "
                         f"— {im.confidence * 100:.0f}%")
    if d.review_reasons:
        lines += ["", "⚠️ Sabab: " + "; ".join(REASONS_UZ.get(r, r) for r in d.review_reasons)]
    lines += ["", "👇 Model to'g'ri topgan bo'lsa — <b>✅</b>, aks holda — <b>✏️</b>."]
    return "\n".join(lines)


def ai_answer_label(d: Diagnosis) -> str:
    """[✅ AI to'g'ri: ...] tugmasidagi nom — model rasmlar bo'yicha umumiy nima degan."""
    return disease_name(overall_label([im.predicted_class for im in d.images]))


def prompt_text(draft: ReviewDraft) -> str:
    """Hozirgi qadam uchun savol."""
    n = draft.image_count
    if draft.step == Step.LABEL:
        i = draft.current_image
        guess = disease_name(draft.model_labels[i])
        where = f"{i + 1}-rasm ({n} tadan)" if n > 1 else "Rasm"
        return f"📌 <b>{where}</b> — qaysi?\n🤖 Model: {html.escape(guess)}"
    if draft.step == Step.NEW_NAME:
        return "🆕 Yangi kasallik <b>nomini</b> yozing (masalan: Pomidor kuyasi — Tuta absoluta):"
    if draft.step == Step.NEW_DESCRIPTION:
        return "📝 <b>Tarifini</b> yozing: qanday belgilari bor, qanday tanib olinadi?"
    if draft.step == Step.NEW_TREATMENT:
        return "💊 <b>Davolash usulini</b> yozing: nima qilish kerak, qaysi preparatlar?"
    if draft.step == Step.NOTE:
        return ("✍️ <b>Qisqa izoh</b> (ixtiyoriy): faqat shu rasmga xos gap, 1–3 jumla.\n"
                "Umumiy ma'lumotni (belgilar, davolash) mijoz kartochkadan ko'radi.")
    if draft.step == Step.CONFIRM:
        return summary_text(draft)
    return "Tugmalardan birini tanlang."


def summary_text(draft: ReviewDraft) -> str:
    """Yuborishdan oldingi xulosa — tasodifiy noto'g'ri bosishdan himoya."""
    lines = ["📋 <b>Tekshiring:</b>"]
    if draft.image_count == 1:
        lines.append(f"Rasm: {label_name(draft.labels[0])}")
    else:
        lines += [f"{i}-rasm: {label_name(label)}" for i, label in enumerate(draft.labels, 1)]
        lines.append(f"Umumiy xulosa: <b>{label_name(overall_label(draft.labels))}</b>")
    if draft.new_name:
        lines += ["", f"🆕 <b>{html.escape(draft.new_name)}</b>",
                  f"📝 {html.escape(draft.new_description or '')}",
                  f"💊 {html.escape(draft.new_treatment or '')}"]
    if draft.note:
        lines += ["", f"✍️ Izoh: {html.escape(draft.note)}"]
    return "\n".join(lines)


def parse_diagnosis_id(text: str | None) -> uuid.UUID | None:
    """Matndan tashxis ID'sini topadi (masalan, /review buyrug'i uchun). Topilmasa — None."""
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
