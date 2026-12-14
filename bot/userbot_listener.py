import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from telethon import events
from telethon.tl.types import User

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.member import GroupMember
from bot.userbot import get_shared_client

logger = logging.getLogger(__name__)


async def _bump_message_count(chat_id: int, sender) -> None:
    sender_id = getattr(sender, "id", None)
    if not sender_id:
        return

    first_name = getattr(sender, "first_name", None)
    last_name = getattr(sender, "last_name", None)
    username = getattr(sender, "username", None)

    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(
                select(GroupMember).where(
                    GroupMember.group_chat_id == chat_id,
                    GroupMember.user_telegram_id == sender_id,
                )
            )
            member = result.scalar_one_or_none()

            if member is None:
                member = GroupMember(
                    group_chat_id=chat_id,
                    user_telegram_id=sender_id,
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
                    # پیام هم‌زمان همان کاربر را insert کرده
                    await session.rollback()
                    result = await session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == chat_id,
                            GroupMember.user_telegram_id == sender_id,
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
            logger.exception(
                "userbot_listener bump failed chat=%s user=%s", chat_id, sender_id
            )
            await session.rollback()


async def start_userbot_listener():
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return None
    if not settings.USERBOT_ENABLED:
        return None

    try:
        client = await get_shared_client()
    except Exception as exc:
        logger.warning("Userbot listener could not start: %s", exc)
        return None

    @client.on(events.NewMessage(incoming=True))
    async def on_message(event):
        try:
            chat = await event.get_chat()
            # فقط سوپرگروه / گروه (نه کانال broadcast)
            if getattr(chat, "broadcast", False):
                return
            if not (getattr(chat, "megagroup", False) or getattr(chat, "gigagroup", False)):
                # بعضی گروه‌های معمولی
                if getattr(chat, "id", None) is None:
                    return

            sender = await event.get_sender()
            if not sender:
                return
            if isinstance(sender, User) and getattr(sender, "bot", False):
                return

            await _bump_message_count(event.chat_id, sender)
        except Exception:
            logger.exception("userbot_listener on_message error")

    logger.info("Userbot listener started (shared client)")
    return client