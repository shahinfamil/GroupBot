import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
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


def parse_id_set(raw: str | None) -> set[int]:
    ids: set[int] = set()
    if not raw:
        return ids
    for part in re.split(r"[\s,،;]+", str(raw).strip()):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            continue
    return ids


def is_forwarded(event: Message) -> bool:
    if getattr(event, "forward_origin", None) is not None:
        return True
    if getattr(event, "forward_from", None) is not None:
        return True
    if getattr(event, "forward_from_chat", None) is not None:
        return True
    if getattr(event, "forward_date", None) is not None:
        return True
    if getattr(event, "is_automatic_forward", False):
        return True
    return False


async def load_flags(chat_id: int) -> dict:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
        if not group or not group.settings:
            logger.warning("enforce: no group/settings for chat_id=%s", chat_id)
            return {}
        s = group.settings
        return {
            "lock_all": bool(s.lock_all),
            "lock_photos": bool(s.lock_photos),
            "lock_videos": bool(s.lock_videos),
            "lock_voices": bool(s.lock_voices),
            "lock_music": bool(getattr(s, "lock_music", False)),
            "lock_gifs": bool(s.lock_gifs),
            "lock_documents": bool(s.lock_documents),
            "lock_links": bool(s.lock_links),
            "lock_forwards": bool(s.lock_forwards),
            "lock_polls": bool(s.lock_polls),
            "lock_ids": bool(getattr(s, "lock_ids", False)),
            "lock_locations": bool(s.lock_locations),
            "lock_games": bool(s.lock_games),
            "lock_inline": bool(s.lock_inline),
            "content_delete_exempt_ids": getattr(s, "content_delete_exempt_ids", None) or "",
            "antiflood_enabled": bool(s.antiflood_enabled),
            "antiflood_limit": int(s.antiflood_limit or 5),
            "antiflood_interval": int(s.antiflood_interval or 10),
            "antiflood_mute_message": s.antiflood_mute_message or "",
        }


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

    # —— پاک‌کردن محتوا ——
    if flags.get("lock_forwards") and is_forwarded(event):
        return True

    if flags.get("lock_locations") and (event.location or event.venue):
        return True

    if flags.get("lock_games") and (event.game or event.dice):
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
    
    if flags.get("lock_ids"):
        text = event.text or event.caption or ""
        if re.search(r"(?<!\d)\d{5,15}(?!\d)", text):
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

        bot = data["bot"]
        flags = await load_flags(event.chat.id)

        if event.text:
            t = event.text.strip().lower()
            if t.startswith(("قفل ", "باز کردن ", "بازکردن ", "باز ", "lock ", "unlock ")):
                return await handler(event, data)

        exempt = parse_id_set(flags.get("content_delete_exempt_ids"))
        if event.from_user.id in exempt:
            return await handler(event, data)

        if should_delete_message(event, flags):
            try:
                await event.delete()
                logger.info(
                    "CONTENT_DELETE ok chat=%s user=%s fwd=%s loc=%s game=%s",
                    event.chat.id,
                    event.from_user.id,
                    is_forwarded(event),
                    bool(event.location or event.venue),
                    bool(event.game or event.dice),
                )
            except Exception as exc:
                logger.warning(
                    "CONTENT_DELETE fail chat=%s user=%s err=%s",
                    event.chat.id,
                    event.from_user.id,
                    exc,
                )
            return None

        if flags.get("antiflood_enabled"):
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
                _antiflood_muted_until[key] = now + 3600
                try:
                    await bot.restrict_chat_member(
                        event.chat.id,
                        event.from_user.id,
                        permissions=ChatPermissions(can_send_messages=False),
                        until_date=muted_until,
                    )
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
                    pass
                stamps.clear()
                return None

        return await handler(event, data)