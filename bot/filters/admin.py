from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery
from aiogram import Bot


class IsAdmin(BaseFilter):
    """چک می‌کند کاربر ادمین یا سازنده گروه باشد"""

    async def __call__(self, event: Message | CallbackQuery, bot: Bot) -> bool:
        user = event.from_user
        if not user:
            return False

        chat = event.chat if isinstance(event, Message) else event.message.chat

        # فقط در گروه و سوپرگروه
        if chat.type not in ("group", "supergroup"):
            return False

        try:
            member = await bot.get_chat_member(chat.id, user.id)
            return member.status in ("creator", "administrator")
        except Exception:
            return False