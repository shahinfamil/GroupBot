import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import ChatPermissions, Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember
from backend.app.models.moderation import ModerationLog

logger = logging.getLogger(__name__)

_message_times: dict[tuple[int, int], list[float]] = defaultdict(list)
_antiflood_muted_until: dict[tuple[int, int], float] = {}


def clear_antiflood_member_state(chat_id: int, user_id: int) -> None:
    key = (chat_id, user_id)
    _antiflood_muted_until.pop(key, None)
    _message_times.pop(key, None)


async def load_flags(chat_id: int) -> dict:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
        if not group or not group.settings:
            return {}
        s = group.settings
        return {
            "lock_all": bool(getattr(s, "lock_all", False)),
            "lock_photos": bool(getattr(s, "lock_photos", False)),
            "lock_videos": bool(getattr(s, "lock_videos", False)),
            "lock_voices": bool(getattr(s, "lock_voices", False)),
            "lock_music": bool(getattr(s, "lock_music", False)),
            "lock_gifs": bool(getattr(s, "lock_gifs", False)),
            "lock_documents": bool(getattr(s, "lock_documents", False)),
            "lock_links": bool(getattr(s, "lock_links", False)),
            "lock_forwards": bool(getattr(s, "lock_forwards", False)),
            "lock_polls": bool(getattr(s, "lock_polls", False)),
            "lock_locations": bool(getattr(s, "lock_locations", False)),
            "lock_games": bool(getattr(s, "lock_games", False)),
            "lock_inline": bool(getattr(s, "lock_inline", False)),
            "lock_ids": bool(getattr(s, "lock_ids", False)),
            "antiflood_enabled": bool(getattr(s, "antiflood_enabled", False)),
            "antiflood_limit": int(getattr(s, "antiflood_limit", None) or 5),
            "antiflood_interval": int(getattr(s, "antiflood_interval", None) or 10),
            "antiflood_mute_message": getattr(s, "antiflood_mute_message", "") or "",
        }


def is_forwarded(event: Message) -> bool:
    return bool(
        event.forward_origin
        or event.forward_from_chat
        or event.forward_from
        or getattr(event, "forward_sender_name", None)
        or getattr(event, "forward_date", None)
    )


def has_numeric_id(text: str | None) -> bool:
    if not text:
        return False
    return bool(re.search(r"(?<!\d)\d{5,20}(?!\d)", text))


def has_id_reference(event: Message) -> bool:
    text = "\n".join(part for part in (event.text, event.caption) if part)
    if has_numeric_id(text) or re.search(r"(?<![\w@])@[A-Za-z][A-Za-z0-9_]{4,31}\b", text):
        return True

    entities = list(event.entities or []) + list(event.caption_entities or [])
    return any(
        getattr(entity, "type", None) == "text_mention"
        and getattr(entity, "user", None) is not None
        for entity in entities
    )


def should_delete_message(event: Message, flags: dict) -> bool:
    if not flags:
        return False

    if flags.get("lock_all"):
        return True

    if flags.get("lock_photos") and (
        event.photo
        or (event.document and (event.document.mime_type or "").startswith("image/"))
    ):
        return True

    if flags.get("lock_videos") and (
        event.video
        or event.video_note
        or (event.document and (event.document.mime_type or "").startswith("video/"))
    ):
        return True

    if flags.get("lock_voices") and event.voice:
        return True

    if flags.get("lock_music"):
        if event.audio:
            return True
        if event.document and (event.document.mime_type or "").lower().startswith("audio/"):
            return True

    if flags.get("lock_gifs") and (event.animation or event.sticker):
        return True

    if flags.get("lock_documents") and event.document:
        return True

    if flags.get("lock_polls") and event.poll:
        return True

    if flags.get("lock_inline") and event.via_bot:
        return True

    if flags.get("lock_forwards") and is_forwarded(event):
        return True

    if flags.get("lock_locations") and (
        event.location is not None
        or event.venue is not None
        or getattr(event, "content_type", None) in ("location", "venue")
    ):
        return True

    if flags.get("lock_games") and (
        event.game is not None
        or getattr(event, "content_type", None) == "game"
    ):
        return True

    if flags.get("lock_links"):
        text = (event.text or event.caption or "").lower()
        entities = list(event.entities or []) + list(event.caption_entities or [])
        if any(getattr(e, "type", None) in ("url", "text_link") for e in entities):
            return True
        patterns = (
            r"https?://",
            r"t\.me/",
            r"telegram\.me/",
            r"www\.",
            r"(?<![\w@])(?:[a-z0-9\-]+\.)+(?:com|net|org|ir|io|me|info|co|tv|app)(?![\w])",
        )
        if any(re.search(p, text, re.I) for p in patterns):
            return True

    if flags.get("lock_ids") and has_id_reference(event):
        return True

    return False


class EnforceMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message):
            return await handler(event, data)
        if event.chat.type not in ("group", "supergroup"):
            return await handler(event, data)
        if not event.from_user or event.from_user.is_bot:
            return await handler(event, data)

        flags = await load_flags(event.chat.id)
        data["group_enforcement_flags"] = flags

        # لاگ تشخیص برای قفل‌های bot-only
        is_loc = event.location is not None or event.venue is not None
        is_fwd = is_forwarded(event)
        is_game = event.game is not None
        is_id = has_id_reference(event)

        if is_loc or is_fwd or is_game or is_id:
            logger.info(
                "LOCK_CHECK chat=%s user=%s loc=%s fwd=%s game=%s id=%s "
                "lock_locations=%s lock_forwards=%s lock_games=%s lock_ids=%s",
                event.chat.id,
                event.from_user.id,
                is_loc,
                is_fwd,
                is_game,
                is_id,
                flags.get("lock_locations"),
                flags.get("lock_forwards"),
                flags.get("lock_games"),
                flags.get("lock_ids"),
            )

        if event.text:
            t = event.text.strip().lower()
            if t.startswith(("قفل ", "باز کردن ", "بازکردن ", "باز ", "lock ", "unlock ")):
                return await handler(event, data)

        if should_delete_message(event, flags):
            try:
                await event.delete()
                logger.info(
                    "LOCK_DELETE ok chat=%s content=%s user=%s",
                    event.chat.id,
                    getattr(event, "content_type", None),
                    event.from_user.id,
                )
            except Exception as exc:
                logger.warning(
                    "LOCK_DELETE fail chat=%s content=%s err=%s",
                    event.chat.id,
                    getattr(event, "content_type", None),
                    exc,
                )
            return None

        return await handler(event, data)


class AntiFloodMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Keep anti-flood in inner middleware: it should only count messages
        # that reach a handler, not every update newly exposed by outer locks.
        if (
            not isinstance(event, Message)
            or event.chat.type not in ("group", "supergroup")
            or not event.from_user
            or event.from_user.is_bot
        ):
            return await handler(event, data)

        if event.text and event.text.strip().lower().startswith(
            ("قفل ", "باز کردن ", "بازکردن ", "باز ", "lock ", "unlock ")
        ):
            return await handler(event, data)

        flags = data.get("group_enforcement_flags")
        if flags is None:
            flags = await load_flags(event.chat.id)

        if not flags.get("antiflood_enabled"):
            return await handler(event, data)

        bot = data["bot"]
        limit = max(2, int(flags.get("antiflood_limit") or 5))
        interval = max(2, int(flags.get("antiflood_interval") or 10))
        now = time.monotonic()
        key = (event.chat.id, event.from_user.id)

        if _antiflood_muted_until.get(key, 0) > now:
            try:
                await event.delete()
            except Exception:
                pass
            return None

        stamps = _message_times[key]
        stamps[:] = [x for x in stamps if now - x <= interval]
        stamps.append(now)

        if len(stamps) >= limit:
            muted_until = datetime.now(timezone.utc) + timedelta(minutes=60)
            try:
                await bot.restrict_chat_member(
                    event.chat.id,
                    event.from_user.id,
                    permissions=ChatPermissions(can_send_messages=False),
                    until_date=muted_until,
                )
            except Exception as exc:
                logger.warning(
                    "ANTIFLOOD_MUTE fail chat=%s user=%s err=%s",
                    event.chat.id,
                    event.from_user.id,
                    exc,
                )
                stamps.clear()
                return await handler(event, data)

            # Only locally delete follow-up messages after Telegram confirmed the mute.
            _antiflood_muted_until[key] = now + 3600
            try:
                async with AsyncSessionLocal() as session:
                    result = await session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == event.chat.id,
                            GroupMember.user_telegram_id == event.from_user.id,
                        )
                    )
                    member = result.scalar_one_or_none()
                    if member:
                        member.status = "muted"
                        member.muted_until = muted_until
                        session.add(
                            ModerationLog(
                                group_chat_id=event.chat.id,
                                user_telegram_id=event.from_user.id,
                                admin_telegram_id=0,
                                action="mute",
                                reason="فلود پیام",
                                details="60 minutes",
                            )
                        )
                        await session.commit()
            except Exception:
                logger.exception(
                    "ANTIFLOOD_LOG fail chat=%s user=%s",
                    event.chat.id,
                    event.from_user.id,
                )

            template = flags.get("antiflood_mute_message") or (
                "کاربر ({mention}) به‌خاطر فلود پیام به مدت {duration} سکوت شد."
            )
            mention = (
                f'<a href="tg://user?id={event.from_user.id}">'
                f"{escape(event.from_user.full_name or 'کاربر')}</a>"
            )
            values = {
                "mention": mention,
                "reason": "فلود پیام",
                "duration": "۱ ساعت",
                "duration_minutes": "۶۰",
            }
            try:
                notice = template.format(**values)
            except (KeyError, ValueError):
                notice = template
                for name, value in values.items():
                    notice = notice.replace("{" + name + "}", value)

            try:
                await event.answer(notice)
            except Exception as exc:
                logger.warning(
                    "ANTIFLOOD_NOTICE fail chat=%s user=%s err=%s",
                    event.chat.id,
                    event.from_user.id,
                    exc,
                )
            stamps.clear()
            return None

        return await handler(event, data)