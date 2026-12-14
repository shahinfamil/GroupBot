import json
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import ChatPermissions, Message, TelegramObject
from sqlalchemy import select

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.member import GroupMember
from backend.app.models.moderation import ModerationLog
from bot.services.template import persian_datetime, to_persian_digits


_message_times = defaultdict(list)
_antiflood_muted_until: dict[tuple[int, int], float] = {}


def clear_antiflood_member_state(chat_id: int, user_id: int) -> None:
    key = (chat_id, user_id)
    _antiflood_muted_until.pop(key, None)
    _message_times.pop(key, None)


def normalize_phrase(text: str | None) -> str:
    if not text:
        return ""
    normalized = " ".join(str(text).strip().lower().replace("‌", " ").split())
    return normalized.strip(" !?؟،,.-_:؛")


def parse_daily_phrases(raw: str | None) -> list[tuple[str, int]]:
    parsed: list[tuple[str, int]] = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        phrase, amount_text = line.rsplit("|", 1)
        phrase = normalize_phrase(phrase)
        try:
            amount = int(amount_text.strip())
        except (TypeError, ValueError):
            continue
        if phrase and amount > 0:
            parsed.append((phrase, amount))
    return list(dict.fromkeys(parsed))


def format_phrase_cooldown(now_dt: datetime, available_dt: datetime) -> str:
    remaining = max(timedelta(0), available_dt - now_dt)
    total_minutes = max(1, int((remaining.total_seconds() + 59) // 60))
    hours, minutes = divmod(total_minutes, 60)

    if hours:
        remaining_text = f"{to_persian_digits(hours)} ساعت"
        if minutes:
            remaining_text += f" و {to_persian_digits(minutes)} دقیقه"
    else:
        remaining_text = f"{to_persian_digits(minutes)} دقیقه"

    local_available = available_dt.astimezone()
    _, time_text = persian_datetime(local_available)
    return f"❌امکان امتیاز دوباره نیست.\n🕒 حدود {remaining_text} دیگر در ساعت {time_text} تلاش کنید."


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

        settings = data.get("group_settings")
        if not settings:
            return await handler(event, data)

        bot = data["bot"]

        is_privileged = False
        try:
            sender = await bot.get_chat_member(event.chat.id, event.from_user.id)
            is_privileged = sender.status in ("creator", "administrator")
        except Exception:
            pass

        text = event.text or event.caption or ""
        should_delete = bool(getattr(settings, "lock_all", False))

        if getattr(settings, "lock_photos", False) and event.photo:
            should_delete = True
        if getattr(settings, "lock_videos", False) and (event.video or getattr(event, "video_note", None)):
            should_delete = True
        if getattr(settings, "lock_voices", False) and (event.voice or getattr(event, "audio", None)):
            should_delete = True
        if getattr(settings, "lock_stickers", False) and event.sticker:
            should_delete = True
        if getattr(settings, "lock_gifs", False) and event.animation:
            should_delete = True
        if getattr(settings, "lock_documents", False) and event.document:
            should_delete = True
        if getattr(settings, "lock_links", False):
            entities = event.entities or event.caption_entities or []
            link_patterns = (
                r"https?://",
                r"t\.me/",
                r"telegram\.me/",
                r"www\.",
                r"(?<![\w@])(?:[a-z0-9\-]+\.)+(?:com|net|org|ir|io|me|info|co|tv|app)(?![\w])",
            )
            lower_text = text.lower()
            if any(entity.type in ("url", "text_link") for entity in entities) or any(
                re.search(pattern, lower_text, re.IGNORECASE) for pattern in link_patterns
            ):
                should_delete = True
        if getattr(settings, "lock_forwards", False) and (
            getattr(event, "forward_origin", None) or getattr(event, "forward_from_chat", None)
        ):
            should_delete = True
        if getattr(settings, "lock_polls", False) and getattr(event, "poll", None):
            should_delete = True
        if getattr(settings, "lock_locations", False) and (event.location or event.venue):
            should_delete = True
        if getattr(settings, "lock_games", False) and event.game:
            should_delete = True
        if getattr(settings, "lock_inline", False) and getattr(event, "via_bot", None):
            should_delete = True

        if is_privileged:
            should_delete = False

        if should_delete:
            try:
                await event.delete()
            except Exception:
                pass
            return None

        if getattr(settings, "antiflood_enabled", False) and not is_privileged:
            limit = max(2, int(getattr(settings, "antiflood_limit", 5) or 5))
            interval = max(2, int(getattr(settings, "antiflood_interval", 10) or 10))
            now = time.monotonic()
            key = (event.chat.id, event.from_user.id)

            if _antiflood_muted_until.get(key, 0) > now:
                try:
                    await event.delete()
                except Exception:
                    pass
                return None

            timestamps = _message_times[key]
            timestamps[:] = [stamp for stamp in timestamps if now - stamp <= interval]
            timestamps.append(now)

            if len(timestamps) >= limit:
                muted_until = datetime.now(timezone.utc) + timedelta(minutes=60)
                _antiflood_muted_until[key] = now + 3600

                try:
                    await bot.restrict_chat_member(
                        chat_id=event.chat.id,
                        user_id=event.from_user.id,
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
                            member.warn_reset_at = muted_until
                            session.add(ModerationLog(
                                group_chat_id=event.chat.id,
                                user_telegram_id=event.from_user.id,
                                admin_telegram_id=0,
                                action="mute",
                                reason="فلود پیام",
                                details="60 minutes",
                            ))
                            await session.commit()

                    template = getattr(settings, "antiflood_mute_message", None)
                    mention = event.from_user.mention_html()
                    text_template = template or "کاربر ({mention}) به‌خاطر تکرار پیام‌ها به مدت {duration} سکوت شد."
                    try:
                        notify_text = text_template.format(
                            mention=mention,
                            reason="فلود پیام",
                            duration="۶۰ دقیقه",
                            duration_minutes="60",
                        )
                    except (KeyError, ValueError):
                        notify_text = text_template.replace("{mention}", mention)
                    await event.reply(notify_text, parse_mode="HTML")
                except Exception:
                    pass

                timestamps.clear()
                return None
        return await handler(event, data)
