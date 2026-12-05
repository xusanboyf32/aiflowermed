"""
Agronom boti — alohida jarayon (sayt bilan birga ishlaydi).

Ishga tushirish (yangi terminal oynasida):
    python -m app.bot

Ikki ishni bir vaqtda bajaradi:
    1. notifier — har N soniyada bazadan yangi so'rovlarni olib, agronomga yuboradi
    2. polling  — agronomning javoblarini qabul qiladi
"""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers import build_router
from app.bot.notifier import ReviewNotifier
from app.bot.review_flow import ReviewFlow
from app.bot.telegram import TelegramReviewSender
from app.core.config import get_settings
from app.db.schema_check import ensure_schema_is_current
from app.db.session import make_engine, make_session_factory
from app.storage.local import LocalImageStorage

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
log = logging.getLogger("bot")


async def main() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token or not settings.agronomist_ids:
        raise SystemExit(".env da AIFM_TELEGRAM_BOT_TOKEN va AIFM_AGRONOMIST_CHAT_IDS yozilmagan")

    engine = make_engine(settings.database_url)
    if settings.check_migrations:
        await ensure_schema_is_current(engine)
    session_factory = make_session_factory(engine)
    bot = Bot(settings.telegram_bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(build_router(ReviewFlow(session_factory), settings.agronomist_ids))

    notifier = ReviewNotifier(session_factory, TelegramReviewSender(bot),
                              LocalImageStorage(settings.storage_dir), settings.agronomist_ids)
    notifier_task = asyncio.create_task(notifier.run_forever(settings.notify_interval_seconds))

    me = await bot.get_me()
    log.info("bot ishga tushdi: @%s | agronomlar: %d ta", me.username, len(settings.agronomist_ids))
    try:
        await dp.start_polling(bot)
    finally:
        notifier_task.cancel()
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
