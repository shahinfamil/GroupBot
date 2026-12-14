import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from telethon import events
from telethon.tl.types import User, PeerUser

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.member import GroupMember
from bot.userbot import get_shared_client

logger = logging.getLogger(__name__)


def _extract_user_id(sender=None, from_id=None) -> int | None:
    if sender is not None and getattr(sender, "id", None):
        if isinstance(sender, User) and getattr(sender, "bot", False):
            return None
        return int(sender.id)
    if isinstance(from_id, PeerUser):
        return int(from_id.user_id)
    return None


async def _bump_message_count(chat_id: int, user_id: int, sender=None) -> None:
    first_name = getattr(sender, "first_name", None) if sender else None
    last_name = getattr(sender, "last_name", None) if sender else None
    username = getattr(sender, "username", None) if sender else None

    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(
                select(GroupMember).where(
                    GroupMember.group_chat_id == chat_id,
                    GroupMember.user_telegram_id == user_id,
                )
            )
            member = result.scalar_one_or_none()

            if member is None:
                member = GroupMember(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    first_name=first_name,
                    last_name=last_name,
                    username=username,
                    role="member",
                    status="active",
                    message_count=1,
                    historical_message_count=0,
                )
                session.add(member)
                try:
                    await session.commit()
                    return
                except IntegrityError:
                    await session.rollback()
                    result = await session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == chat_id,
                            GroupMember.user_telegram_id == user_id,
                        )
                    )
                    member = result.scalar_one_or_none()
                    if member is None:
                        return

            if first_name and not member.first_name:
                member.first_name = first_name
            if last_name and not member.last_name:
                member.last_name = last_name
            if username and not member.username:
                member.username = username

            member.message_count = (member.message_count or 0) + 1
            await session.commit()
        except Exception:
            logger.exception("bump failed chat=%s user=%s", chat_id, user_id)
            await session.rollback()


async def start_userbot_listener():
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return None
    if not getattr(settings, "USERBOT_ENABLED", False):
        return None

    try:
        client = await get_shared_client()
    except Exception as exc:
        logger.warning("Userbot listener could not start: %s", exc)
        return None

    # بدون incoming=True تا همه پیام‌های گروه گرفته شود
    @client.on(events.NewMessage)
    async def on_message(event):
        try:
            if not event.is_group:
                return

            sender = await event.get_sender()
            user_id = _extract_user_id(sender=sender, from_id=event.message.from_id)
            if not user_id:
                return

            await _bump_message_count(event.chat_id, user_id, sender)
        except Exception:
            logger.exception("userbot_listener on_message error")

    logger.info("Userbot listener started (all group messages)")
    return client