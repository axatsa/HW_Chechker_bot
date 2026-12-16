import asyncio
import logging
import os

os.environ.setdefault("MPLCONFIGDIR", "data/.matplotlib")

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from config import load_settings
from handlers.admin import router as admin_router
from handlers.callbacks import router as callbacks_router
from handlers.homework import router as homework_router
from handlers.start import router as start_router
from middlewares.album import MediaGroupMiddleware
from middlewares.ratelimit import RateLimitMiddleware
from services.gemini import GeminiService
from storage.db import Database
from storage.fsm_sqlite import SQLiteStorage
from utils.logging_config import configure_logging


async def main():
    settings = load_settings()
    configure_logging()
    db = Database(settings.db_path)
    await db.init()
    storage = SQLiteStorage(db)
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher(storage=storage)
    gemini = await asyncio.to_thread(
        GeminiService, settings.gemini_tokens, cooldown_seconds=settings.cooldown_seconds
    )

    dp["db"] = db
    dp["settings"] = settings
    dp["gemini"] = gemini
    dp.include_routers(start_router, callbacks_router, admin_router, homework_router)
    dp.message.middleware(MediaGroupMiddleware(latency=settings.album_latency))
    limiter = RateLimitMiddleware(limit=settings.rate_limit, allowed_users=settings.allowed_users or ())
    dp.message.middleware(limiter)
    dp.callback_query.middleware(limiter)

    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Начать работу"),
            BotCommand(command="math", description="Математика"),
            BotCommand(command="checkmath", description="Проверить моё решение"),
            BotCommand(command="english", description="Английский / IELTS"),
            BotCommand(command="general", description="General English"),
            BotCommand(command="ielts", description="IELTS Writing и Speaking"),
            BotCommand(command="tests", description="Тесты по английскому"),
            BotCommand(command="stats", description="Статистика (админ)"),
            BotCommand(command="tokens", description="Статус ключей (админ)"),
            BotCommand(command="help", description="Справка"),
        ])
        logging.info("Bot is ready; starting polling")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        await storage.close()


if __name__ == "__main__":
    asyncio.run(main())
