import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.member import GroupMember

logger = logging.getLogger(__name__)


class MessageCountMiddleware(BaseMiddleware):
    """شمارش زنده پیام‌های گروه — فقط از طریق Bot API روی message_count."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        result = await handler(event, data)

        if not isinstance(event, Message):
            return result
        if event.chat.type not in ("group", "supergroup"):
            return result
        if not event.from_user or event.from_user.is_bot:
            return result

        chat_id = event.chat.id
        user_id = event.from_user.id

        try:
            async with AsyncSessionLocal() as session:
                row = await session.execute(
                    select(GroupMember).where(
                        GroupMember.group_chat_id == chat_id,
                        GroupMember.user_telegram_id == user_id,
                    )
                )
                member = row.scalar_one_or_none()

                if member:
                    member.message_count = (member.message_count or 0) + 1
                    await session.commit()
                else:
                    session.add(
                        GroupMember(
                            group_chat_id=chat_id,
                            user_telegram_id=user_id,
                            first_name=event.from_user.first_name,
                            last_name=event.from_user.last_name,
                            username=event.from_user.username,
                            role="member",
                            status="active",
                            message_count=1,
                            historical_message_count=0,
                        )
                    )
                    try:
                        await session.commit()
                    except IntegrityError:
                        await session.rollback()
                        row = await session.execute(
                            select(GroupMember).where(
                                GroupMember.group_chat_id == chat_id,
                                GroupMember.user_telegram_id == user_id,
                            )
                        )
                        member = row.scalar_one_or_none()
                        if member:
                            member.message_count = (member.message_count or 0) + 1
                            await session.commit()
        except Exception:
            logger.exception(
                "live count failed chat=%s user=%s", chat_id, user_id
            )

        return result