import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group

_settings_cache: dict[int, tuple[float, Any]] = {}


def clear_settings_cache(chat_id: int | None = None) -> None:
    if chat_id is None:
        _settings_cache.clear()
    else:
        _settings_cache.pop(chat_id, None)


class GroupSettingsMiddleware(BaseMiddleware):
    def __init__(self, ttl_seconds: int = 3) -> None:
        self._ttl = ttl_seconds

    async def get_cached(self, chat_id: int) -> Any:
        now = time.monotonic()
        cached = _settings_cache.get(chat_id)
        if cached:
            expires_at, settings = cached
            if expires_at > now:
                return settings

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group)
                .options(selectinload(Group.settings))
                .where(Group.chat_id == chat_id)
            )
            group = result.scalar_one_or_none()
            settings = group.settings if group else None
            # قبل از بسته شدن session همه فیلدهای لازم را بخوانیم
            if settings is not None:
                _ = (
                    settings.lock_all,
                    settings.lock_photos,
                    settings.lock_videos,
                    settings.lock_voices,
                    settings.lock_stickers,
                    settings.lock_gifs,
                    settings.lock_documents,
                    settings.lock_links,
                    settings.lock_forwards,
                    settings.lock_polls,
                    settings.lock_locations,
                    settings.lock_games,
                    settings.lock_inline,
                    settings.lock_reactions,
                    settings.antiflood_enabled,
                    settings.antiflood_limit,
                    settings.antiflood_interval,
                    settings.antiflood_mute_message,
                    settings.custom_replies_enabled,
                    settings.daily_points_enabled,
                )

        _settings_cache[chat_id] = (now + self._ttl, settings)
        return settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat = getattr(event, "chat", None)
        chat_type = getattr(chat, "type", None)
        if chat and chat_type in ("group", "supergroup"):
            data["group_settings"] = await self.get_cached(chat.id)
        return await handler(event, data)