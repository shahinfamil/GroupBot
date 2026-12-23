import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from backend.app.core.config import settings
from bot.handlers import main_router
from bot.single_instance import acquire_bot_lock, release_bot_lock

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    bot = Bot(
        token=settings.BOT_TOKEN,
        session=AiohttpSession(timeout=10),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    from bot.middlewares.settings import GroupSettingsMiddleware
    from bot.middlewares.enforce import AntiFloodMiddleware, EnforceMiddleware
    from bot.middlewares.message_count import MessageCountMiddleware

    dp.message.middleware(GroupSettingsMiddleware(ttl_seconds=0))
    dp.message.middleware(AntiFloodMiddleware())
    dp.message.middleware(MessageCountMiddleware())
    dp.message.outer_middleware(EnforceMiddleware())

    dp.include_router(main_router)

    from bot.userbot_listener import start_userbot_listener

    try:
        userbot_client = await start_userbot_listener()
    except Exception as exc:
        logger.warning(
            "Userbot unavailable; continuing with bot API only: %s",
            exc,
        )
        userbot_client = None

    from bot.userbot import userbot_extraction_worker

    extraction_worker_task = asyncio.create_task(userbot_extraction_worker())

    try:
        await asyncio.wait_for(bot.delete_webhook(drop_pending_updates=True), timeout=12)
    except Exception as exc:
        logger.error("Cannot reach Telegram Bot API: %s", exc)

    logger.info("Starting bot...")

    try:
        await dp.start_polling(
            bot,
            allowed_updates=["message", "callback_query", "chat_member", "my_chat_member"],
        )
    finally:
        extraction_worker_task.cancel()
        try:
            await extraction_worker_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    acquire_bot_lock()
    try:
        asyncio.run(main())
    except Exception as e:
        logger.error(f"Error while running the bot: {e}")
    finally:
        release_bot_lock()