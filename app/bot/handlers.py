"""
Bot buyruqlari va tugmalari (aiogram). Faqat agronomlar ro'yxatidagilar bilan ishlaydi.

Handler'lar yupqa: tugma bosilsa → ReviewDraft metodi → keyingi savol (prompt_text + keyboard_for).
Qarorlar (qaysi qadam keyin, matn yaroqlimi) draft.py va review_flow.py da — ular alohida test qilinadi.

Qoralama FSM xotirasida turadi (har bir agronom uchun alohida). Agronom boshqa so'rovni
boshlasa, oldingi tugallanmagan qoralama o'rniga yangisi yoziladi.
"""

from __future__ import annotations

import uuid

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.draft import TEXT_STEPS, DraftError, ReviewDraft
from app.bot.keyboards import keyboard_for, request_keyboard
from app.bot.messages import RESULT_TEXT, parse_diagnosis_id, prompt_text, summary_text
from app.bot.review_flow import ReviewFlow, ReviewTarget, SubmitResult
from app.domain.diseases import disease_name
from app.domain.labels import LABEL_IDS, overall_label

HTML = "HTML"


async def load(state: FSMContext) -> ReviewDraft | None:
    data = (await state.get_data()).get("draft")
    return ReviewDraft.from_dict(data) if data else None


async def save(state: FSMContext, draft: ReviewDraft) -> None:
    await state.update_data(draft=draft.to_dict())


async def ask(message: Message, draft: ReviewDraft) -> None:
    """Keyingi savolni yangi xabar qilib yuboradi."""
    await message.answer(prompt_text(draft), reply_markup=keyboard_for(draft), parse_mode=HTML)


def build_router(flow: ReviewFlow, agronomist_ids: set[int]) -> Router:
    router = Router()
    router.message.filter(F.from_user.id.in_(agronomist_ids))
    router.callback_query.filter(F.from_user.id.in_(agronomist_ids))

    @router.message(CommandStart())
    async def start(message: Message):
        await message.answer("👋 Salom! Model ikkilangan so'rovlar shu yerga keladi.\n"
                             "Har bir so'rov ostidagi tugmalarni bosing.\n"
                             "/pending — kutayotganlar soni\n/review <ID> — eski so'rovga tugmalar")

    @router.message(Command("pending"))
    async def pending(message: Message):
        await message.answer(f"⏳ Javob kutayotgan so'rovlar: {await flow.pending_count()} ta")

    async def offer(message: Message, diagnosis_id: uuid.UUID) -> None:
        """Eski (tugmasiz) so'rov uchun tugmalarni qayta chiqarish."""
        target = await flow.target(diagnosis_id)
        if isinstance(target, SubmitResult):
            await message.answer(RESULT_TEXT[target])
            return
        ai = disease_name(overall_label(target.model_labels))
        await message.answer(f"🆔 <code>{diagnosis_id}</code>\nTanlang:", parse_mode=HTML,
                             reply_markup=request_keyboard(diagnosis_id, ai))

    @router.message(Command("review"))
    async def review_command(message: Message):
        diagnosis_id = parse_diagnosis_id("🆔 " + (message.text or "").removeprefix("/review").strip())
        if diagnosis_id is None:
            await message.answer("Foydalanish: /review <so'rov ID>")
            return
        await offer(message, diagnosis_id)

    # ───────────── 1. So'rov ostidagi tugmalar ─────────────

    @router.callback_query(F.data.startswith(("ok:", "fix:")))
    async def begin(callback: CallbackQuery, state: FSMContext):
        action, raw_id = callback.data.split(":", 1)
        target = await flow.target(uuid.UUID(raw_id))
        if isinstance(target, SubmitResult):
            await callback.answer(RESULT_TEXT[target], show_alert=True)
            return
        draft = start_draft(target)
        if action == "ok":
            draft.accept_ai()
        else:
            draft.start_manual()
        await save(state, draft)
        await callback.answer()
        await ask(callback.message, draft)

    # ───────────── 2. Belgilar ─────────────

    @router.callback_query(F.data.startswith("lb:") | (F.data == "rest"))
    async def label(callback: CallbackQuery, state: FSMContext):
        draft = await load(state)
        if draft is None:
            await callback.answer("Qoralama topilmadi — so'rov ostidagi tugmani qayta bosing.",
                                  show_alert=True)
            return
        try:
            if callback.data == "rest":
                draft.choose_rest()
            else:
                draft.choose(LABEL_IDS[int(callback.data.split(":")[1])])
        except DraftError as e:
            await callback.answer(str(e), show_alert=True)
            return
        await save(state, draft)
        await callback.answer()
        await callback.message.edit_reply_markup(reply_markup=None)   # eski tugmalar qayta bosilmasin
        await ask(callback.message, draft)

    # ───────────── 3. Izohsiz / Yuborish / Qaytadan ─────────────

    @router.callback_query(F.data.in_({"skip", "send", "redo"}))
    async def finish(callback: CallbackQuery, state: FSMContext):
        draft = await load(state)
        if draft is None:
            await callback.answer("Qoralama topilmadi — so'rov ostidagi tugmani qayta bosing.",
                                  show_alert=True)
            return
        try:
            if callback.data == "skip":
                draft.skip_note()
            elif callback.data == "redo":
                draft.start_manual()
            else:
                result = await flow.submit(uuid.UUID(draft.diagnosis_id),
                                           draft.to_review(callback.from_user.id))
                await state.clear()
                text = (f"{RESULT_TEXT[result]}\n\n{summary_text(draft)}"
                        if result == SubmitResult.SAVED else RESULT_TEXT[result])
                await callback.message.edit_text(text, parse_mode=HTML)
                await callback.answer()
                return
        except DraftError as e:
            await callback.answer(str(e), show_alert=True)
            return
        await save(state, draft)
        await callback.answer()
        await callback.message.edit_reply_markup(reply_markup=None)
        await ask(callback.message, draft)

    # ───────────── 4. Matn (yangi kasallik, izoh) ─────────────

    @router.message(F.text)
    async def text(message: Message, state: FSMContext):
        draft = await load(state)
        if draft is None or draft.step not in TEXT_STEPS:
            # Eski formatdagi so'rovga Reply qilingan bo'lsa — tugmalarni chiqaramiz
            if message.reply_to_message and (
                    did := parse_diagnosis_id(message.reply_to_message.text)):
                await offer(message, did)
                return
            await message.answer("So'rov xabari ostidagi tugmalardan foydalaning. /pending")
            return
        try:
            draft.set_text(message.text)
        except DraftError as e:
            await message.answer(f"⚠️ {e}")
            return
        await save(state, draft)
        await ask(message, draft)

    return router


def start_draft(target: ReviewTarget) -> ReviewDraft:
    return ReviewDraft(diagnosis_id=str(target.diagnosis_id), model_labels=target.model_labels)
