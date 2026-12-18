import logging

from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from bot.services.ai_quota import reset_time_label, try_consume
from bot.services.gemini import ask_gemini

router = Router()
logger = logging.getLogger(__name__)


async def load_group_ai_settings(chat_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
        if not group or not group.settings:
            return None
        return group.settings


def extract_prompt(message: Message, prefix: str) -> str | None:
    text = (message.text or message.caption or "").strip()
    if not text:
        return None

    prefix = (prefix or "هوشمند").strip()
    lower = text.lower()
    p = prefix.lower()

    # ریپلای روی ربات: کل متن سوال است
    if message.reply_to_message and message.reply_to_message.from_user:
        if message.reply_to_message.from_user.is_bot:
            # اگر با پیشوند شروع شده، پیشوند را بردار
            if lower.startswith(p):
                return text[len(prefix):].strip() or text
            return text

    if lower.startswith(p):
        rest = text[len(prefix):].strip(" \n\t:：-")
        return rest or None

    return None


@router.message(F.chat.type.in_({"group", "supergroup"}))
async def ai_group_handler(message: Message):
    if not message.from_user or message.from_user.is_bot:
        return

    settings = await load_group_ai_settings(message.chat.id)
    if not settings or not getattr(settings, "ai_enabled", False):
        return
    if not getattr(settings, "ai_group_enabled", False):
        return

    prefix = getattr(settings, "ai_trigger_prefix", None) or "هوشمند"
    only_reply = bool(getattr(settings, "ai_only_reply", True))

    if only_reply:
        if not (
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.is_bot
        ):
            # بدون ریپلای فقط اگر با پیشوند شروع شود هم می‌توانی اجازه بدهی:
            text = (message.text or "").strip().lower()
            if not text.startswith(prefix.strip().lower()):
                return

    prompt = extract_prompt(message, prefix)
    if not prompt:
        return

    limit = int(getattr(settings, "ai_daily_limit", 20) or 20)
    ok, used = await try_consume(message.from_user.id, limit)
    if not ok:
        tmpl = getattr(settings, "ai_quota_message", None) or (
            "کوپن هوش مصنوعی‌ات تموم شده.\nتا ساعت {reset_time} صبر کن."
        )
        await message.reply(
            tmpl.replace("{reset_time}", reset_time_label())
        )
        return

    status = await message.reply("در حال فکر کردن...")
    system_prompt = getattr(settings, "ai_system_prompt", None) or ""
    answer = await ask_gemini(prompt, system_prompt)
    try:
        await status.edit_text(answer[:4000])
    except Exception:
        await message.reply(answer[:4000])


@router.message(F.chat.type == "private")
async def ai_private_handler(message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not message.text:
        return

    # در پیوی: با پیشوند پیش‌فرض یا هر متنی بعد از /ai
    text = message.text.strip()
    prompt = None
    if text.startswith("/ai"):
        prompt = text[3:].strip() or None
    else:
        # بدون پیشوند هم در پیوی جواب بده (اختیاری)
        prompt = text

    if not prompt:
        return

    # تنظیمات سراسری ساده برای پیوی
    limit = 20
    ok, used = await try_consume(message.from_user.id, limit)
    if not ok:
        await message.reply(
            f"کوپن هوش مصنوعی‌ات تموم شده.\nتا ساعت {reset_time_label()} صبر کن."
        )
        return

    status = await message.reply("در حال فکر کردن...")
    answer = await ask_gemini(
        prompt,
        "تو یک دستیار مفید هستی. کوتاه و به فارسی جواب بده.",
    )
    try:
        await status.edit_text(answer[:4000])
    except Exception:
        await message.reply(answer[:4000])