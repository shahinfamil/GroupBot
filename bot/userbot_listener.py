from telethon import events
from telethon.tl.types import User
from sqlalchemy import select

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.member import GroupMember
from bot.userbot import get_shared_client


async def start_userbot_listener():
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return None
    if not settings.USERBOT_ENABLED:
        return None

    try:
        client = await get_shared_client()
    except Exception:
        return None

    @client.on(events.NewMessage(incoming=True))
    async def on_message(event):
        chat = await event.get_chat()
        if not getattr(chat, "broadcast", False) and getattr(chat, "megagroup", False):
            sender = await event.get_sender()
            if not sender or isinstance(sender, User) and getattr(sender, "bot", False):
                return

            sender_id = getattr(sender, "id", None)
            if not sender_id:
                return

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(GroupMember).where(
                        GroupMember.group_chat_id == event.chat_id,
                        GroupMember.user_telegram_id == sender_id,
                    )
                )
                member = result.scalar_one_or_none()
                if not member:
                    member = GroupMember(
                        group_chat_id=event.chat_id,
                        user_telegram_id=sender_id,
                        first_name=getattr(sender, "first_name", None),
                        last_name=getattr(sender, "last_name", None),
                        username=getattr(sender, "username", None),
                        role="member",
                        status="active",
                    )
                    session.add(member)
                member.message_count = (member.message_count or 0) + 1
                await session.commit()

    return client