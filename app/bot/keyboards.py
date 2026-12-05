"""
Bot tugmalari.

Telegram cheklovi: callback_data 64 baytdan oshmasligi kerak.
Shuning uchun kasallik nomi emas, qisqa kod yuboriladi:
    ok:<uuid>   — ✅ AI to'g'ri          fix:<uuid> — ✏️ Boshqa tashxis
    lb:<raqam>  — belgi (LABEL_IDS tartibi)  rest — ⬇️ qolganlari ham shu
    skip — ⏭ izohsiz    send — ✅ yuborish    redo — ✏️ qaytadan
"""

from __future__ import annotations

import uuid

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.draft import ReviewDraft, Step
from app.domain.labels import LABEL_IDS, REVIEW_LABELS

B = InlineKeyboardButton


def request_keyboard(diagnosis_id: uuid.UUID, ai_label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text=f"✅ AI to'g'ri: {ai_label}", callback_data=f"ok:{diagnosis_id}")],
        [B(text="✏️ Boshqa tashxis", callback_data=f"fix:{diagnosis_id}")],
    ])


def label_keyboard(with_rest: bool = False) -> InlineKeyboardMarkup:
    buttons = [B(text=REVIEW_LABELS[lid], callback_data=f"lb:{i}") for i, lid in enumerate(LABEL_IDS)]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    if with_rest:
        rows.append([B(text="⬇️ Qolganlari ham shu", callback_data="rest")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def keyboard_for(draft: ReviewDraft) -> InlineKeyboardMarkup | None:
    """Hozirgi qadamga mos tugmalar (matn kutilayotgan qadamlarda — tugma yo'q yoki faqat ⏭)."""
    if draft.step == Step.LABEL:
        return label_keyboard(with_rest=draft.current_image > 0)
    if draft.step == Step.NOTE:
        return InlineKeyboardMarkup(inline_keyboard=[[B(text="⏭ Izohsiz", callback_data="skip")]])
    if draft.step == Step.CONFIRM:
        return InlineKeyboardMarkup(inline_keyboard=[[
            B(text="✅ Yuborish", callback_data="send"), B(text="✏️ Qaytadan", callback_data="redo"),
        ]])
    return None
