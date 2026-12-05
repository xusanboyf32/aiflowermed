"""Telegram'ga haqiqiy yuborish (aiogram). ReviewSender protokolining Telegram versiyasi."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import BufferedInputFile, InputMediaPhoto

from app.bot.keyboards import request_keyboard
from app.bot.messages import ai_answer_label, review_request_text
from app.db.models import Diagnosis


class TelegramReviewSender:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def send_review_request(self, chat_id: int, diagnosis: Diagnosis, images: list[bytes]) -> None:
        # Har bir rasm ostida raqami — agronom "2-rasm qaysi?" savolida qaysi rasmligini biladi
        photos = [BufferedInputFile(data, filename=f"{i}.jpg") for i, data in enumerate(images)]
        if len(photos) == 1:
            await self.bot.send_photo(chat_id, photos[0])
        elif photos:
            await self.bot.send_media_group(
                chat_id, [InputMediaPhoto(media=p, caption=f"{i}-rasm") for i, p in enumerate(photos, 1)])
        await self.bot.send_message(
            chat_id, review_request_text(diagnosis), parse_mode="HTML",
            reply_markup=request_keyboard(diagnosis.id, ai_answer_label(diagnosis)))
