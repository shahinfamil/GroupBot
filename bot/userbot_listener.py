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


async def start_userbot_listener():
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return None
    if not getattr(settings, "USERBOT_ENABLED", False):
        return None

    try:
        client = await get_shared_client()
    except Exception as exc:
        logger.warning("listener start failed: %s", exc)
        return None

    @client.on(events.NewMessage)
    async def on_message(event):
        try:
            if not event.is_group:
                return

            sender = await event.get_sender()
            if not sender:
                return
            if isinstance(sender, User) and getattr(sender, "bot", False):
                return

            sender_id = getattr(sender, "id", None)
            if not sender_id:
                return

            chat_id = event.chat_id

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(GroupMember).where(
                        GroupMember.group_chat_id == chat_id,
                        GroupMember.user_telegram_id == sender_id,
                    )
                )
                member = result.scalar_one_or_none()

                if member:
                    member.message_count = (member.message_count or 0) + 1
                    await session.commit()
                    return

                member = GroupMember(
                    group_chat_id=chat_id,
                    user_telegram_id=sender_id,
                    first_name=getattr(sender, "first_name", None),
                    last_name=getattr(sender, "last_name", None),
                    username=getattr(sender, "username", None),
                    role="member",
                    status="active",
                    message_count=1,
                    historical_message_count=0,
                )
                session.add(member)
                try:
                    await session.commit()
                except IntegrityError:
                    await session.rollback()
                    result = await session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == chat_id,
                            GroupMember.user_telegram_id == sender_id,
                        )
                    )
                    member = result.scalar_one_or_none()
                    if not member:
                        return
                    member.message_count = (member.message_count or 0) + 1
                    await session.commit()
        except Exception:
            logger.exception("listener on_message error")

    logger.info("Userbot listener started")
    return client