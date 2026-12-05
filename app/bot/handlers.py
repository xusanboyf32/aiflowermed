"""
Bot buyruqlari va javoblari (aiogram).

Faqat agronomlar ro'yxatidagi odamlar bilan ishlaydi — boshqalarga javob bermaydi.

Oqim:
    bot:     [rasm]  +  "🆔 7f3a... Model taxmini: ... Reply qiling"
    agronom: (Reply) "Bu kech fitoftoroz, nam havo sabab. Kasal barglarni olib tashlang..."
    bot:     "Toifani tanlang:" [Fitoftoroz] [Alternarioz] ... [🆕 Yo'q kasallik] [❓ Aniqlab bo'lmaydi]
    agronom: [Fitoftoroz]
    bot:     "✅ Saqlandi. Foydalanuvchi javobni ko'radi."
"""

from __future__ import annotations

import uuid

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.messages import parse_diagnosis_id
from app.bot.review_flow import MIN_ANSWER_LENGTH, ReviewFlow, SubmitResult, check_answer
from app.domain.labels import LABEL_IDS, REVIEW_LABELS

RESULT_TEXT = {
    SubmitResult.SAVED: "✅ Saqlandi. Foydalanuvchi javobni o'z sahifasida ko'radi.",
    SubmitResult.NOT_FOUND: "❌ Bunday tashxis topilmadi.",
    SubmitResult.ALREADY_REVIEWED: "ℹ️ Bu so'rovga allaqachon javob berilgan. Birinchi javob saqlab qolindi.",
    SubmitResult.BAD_LABEL: "❌ Noma'lum toifa.",
    SubmitResult.TOO_SHORT: f"✍️ Javob juda qisqa (kamida {MIN_ANSWER_LENGTH} belgi). Qayta yozing.",
}


def label_keyboard() -> InlineKeyboardMarkup:
    # callback_data 64 baytdan oshmasligi kerak → nom emas, tartib raqami yuboriladi
    buttons = [InlineKeyboardButton(text=REVIEW_LABELS[lid], callback_data=f"lbl:{i}")
               for i, lid in enumerate(LABEL_IDS)]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_router(flow: ReviewFlow, agronomist_ids: set[int]) -> Router:
    router = Router()
    router.message.filter(F.from_user.id.in_(agronomist_ids))
    router.callback_query.filter(F.from_user.id.in_(agronomist_ids))

    @router.message(CommandStart())
    async def start(message: Message):
        await message.answer("👋 Salom! Model ikkilangan so'rovlar shu yerga keladi.\n"
                             "Javob berish uchun xabarga Reply qiling.\n/pending — kutayotganlar soni")

    @router.message(Command("pending"))
    async def pending(message: Message):
        await message.answer(f"⏳ Javob kutayotgan so'rovlar: {await flow.pending_count()} ta")

    @router.message(F.reply_to_message, F.text)
    async def answer(message: Message, state: FSMContext):
        diagnosis_id = parse_diagnosis_id(message.reply_to_message.text)
        if diagnosis_id is None:
            await message.answer("Bu xabarga emas — 🆔 qatori bor xabarga Reply qiling.")
            return
        if problem := check_answer(message.text):
            await message.answer(RESULT_TEXT[problem])
            return
        await state.update_data(diagnosis_id=str(diagnosis_id), answer=message.text)
        await message.answer("📌 O'qitish uchun toifani tanlang:", reply_markup=label_keyboard())

    @router.callback_query(F.data.startswith("lbl:"))
    async def choose_label(callback: CallbackQuery, state: FSMContext):
        data = await state.get_data()
        if "diagnosis_id" not in data:
            await callback.answer("Javob topilmadi — xabarga qayta Reply qiling.", show_alert=True)
            return
        label = LABEL_IDS[int(callback.data.split(":")[1])]
        result = await flow.submit(uuid.UUID(data["diagnosis_id"]), data["answer"], label)
        await state.clear()
        await callback.message.edit_text(
            f"{RESULT_TEXT[result]}\nToifa: {REVIEW_LABELS[label]}" if result == SubmitResult.SAVED
            else RESULT_TEXT[result])
        await callback.answer()

    @router.message()
    async def fallback(message: Message):
        await message.answer("Javob berish uchun 🆔 qatori bor xabarga Reply qiling. /pending")

    return router
