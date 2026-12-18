import logging

from backend.app.core.config import settings
from bot.userbot import get_shared_client

logger = logging.getLogger(__name__)


async def start_userbot_listener():
    """
    فقط اتصال userbot را برای اسکن تاریخچه آماده می‌کند.
    شمارش زنده پیام انجام نمی‌شود (آن با Bot API است).
    """
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        logger.warning("Userbot skipped: TELEGRAM_API_ID/HASH missing")
        return None
    if not getattr(settings, "USERBOT_ENABLED", True):
        logger.warning("Userbot skipped: USERBOT_ENABLED=false")
        return None

    try:
        client = await get_shared_client()
    except Exception as exc:
        logger.warning("userbot connect failed: %s", exc)
        return None

    logger.info("Userbot ready (history scan only; no live message counting)")
    return client