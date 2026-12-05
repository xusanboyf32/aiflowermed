"""Telegram'ga haqiqiy yuborish (aiogram). ReviewSender protokolining Telegram versiyasi."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import BufferedInputFile, InputMediaPhoto

from app.bot.messages import review_request_text
from app.db.models import Diagnosis


class TelegramReviewSender:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def send_review_request(self, chat_id: int, diagnosis: Diagnosis, images: list[bytes]) -> None:
        photos = [BufferedInputFile(data, filename=f"{i}.jpg") for i, data in enumerate(images)]
        if len(photos) == 1:
            await self.bot.send_photo(chat_id, photos[0])
        elif photos:
            await self.bot.send_media_group(chat_id, [InputMediaPhoto(media=p) for p in photos])
        # Matn alohida xabar: agronom aynan SHUNGA Reply qiladi (unda 🆔 bor)
        await self.bot.send_message(chat_id, review_request_text(diagnosis), parse_mode="HTML")
