import logging

from aiogram import Router
from aiogram.filters import Filter
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.core.config import settings as app_settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from bot.services.ai_quota import reset_time_label, try_consume
from bot.services.gemini import ask_gemini
from bot.services.shahin_wiki import (
    build_context_block,
    fetch_shahin_discography,
    looks_music_related,
)
from bot.services.web_search import needs_web_search, tavily_research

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


class IsGroupAiRequest(Filter):
    """فقط وقتی پیام واقعاً درخواست AI است True می‌شود."""

    async def __call__(self, message: Message) -> bool:
        if not message.from_user or message.from_user.is_bot:
            return False
        if message.chat.type not in ("group", "supergroup"):
            return False

        text = (message.text or message.caption or "").strip()
        if not text:
            return False

        settings = await load_group_ai_settings(message.chat.id)
        if not settings or not getattr(settings, "ai_enabled", False):
            return False
        if not getattr(settings, "ai_group_enabled", False):
            return False

        prefix = (getattr(settings, "ai_trigger_prefix", None) or "هوشمند").strip()
        only_reply = bool(getattr(settings, "ai_only_reply", True))
        lower = text.lower()
        p = prefix.lower()

        replied_to_bot = bool(
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.is_bot
        )

        if only_reply:
            if replied_to_bot:
                return True
            return lower.startswith(p)

        return lower.startswith(p)


class IsPrivateAiRequest(Filter):
    async def __call__(self, message: Message) -> bool:
        if not message.from_user or message.from_user.is_bot:
            return False
        if message.chat.type != "private":
            return False
        text = (message.text or "").strip()
        if not text:
            return False
        lower = text.lower()
        if lower.startswith("/ai"):
            return True
        if lower.startswith("هوشمند"):
            return True
        return False


def extract_group_prompt(message: Message, prefix: str) -> str:
    text = (message.text or message.caption or "").strip()
    prefix = (prefix or "هوشمند").strip()
    lower = text.lower()
    p = prefix.lower()

    if (
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.is_bot
    ):
        if lower.startswith(p):
            rest = text[len(prefix) :].strip(" \n\t:：-")
            return rest or text
        return text

    if lower.startswith(p):
        return text[len(prefix) :].strip(" \n\t:：-")
    return text


def map_ai_error(code: str, settings=None) -> str:
    if code == "rate_limit":
        if settings is not None:
            return getattr(settings, "ai_rate_limit_message", None) or (
                "الان سهمیه سرویس هوش مصنوعی پر است. کمی بعد دوباره تلاش کن."
            )
        return "الان سهمیه سرویس هوش مصنوعی پر است. کمی بعد دوباره تلاش کن."

    if code == "no_key":
        return "کلید Gemini روی سرور تنظیم نشده است."

    if settings is not None:
        return getattr(settings, "ai_error_message", None) or (
            "خطا در ارتباط با هوش مصنوعی. بعداً دوباره تلاش کن."
        )
    return "خطا در ارتباط با هوش مصنوعی. بعداً دوباره تلاش کن."


async def build_enriched_system_prompt(base_prompt: str, user_prompt: str) -> str:
    """ویکی شاهین + در صورت نیاز Tavily Research را به system prompt اضافه می‌کند."""
    system_prompt = (base_prompt or "").strip()
    extra_parts: list[str] = []

    # موسیقی / شاهین → ویکی + لیست پشتیبان
    if looks_music_related(user_prompt) or ("شاهین" in user_prompt) or ("نجفی" in user_prompt):
        try:
            disco = await fetch_shahin_discography()
            extra_parts.append(build_context_block(disco))
        except Exception:
            logger.exception("wiki context failed")

    # Tavily Research برای سوالاتی که به وب نیاز دارند
    if needs_web_search(user_prompt) and (getattr(app_settings, "TAVILY_API_KEY", "") or "").strip():
        try:
            research = await tavily_research(user_prompt)
            if research:
                extra_parts.append(
                    "[گزارش تحقیق وب Tavily Research — مبنای واقعیت‌ها]\n"
                    "اگر با منبع ویکی تضاد داشت، برای آلبوم/ترک شاهین اولویت با ویکی است.\n\n"
                    + research
                )
        except Exception:
            logger.exception("tavily research context failed")

    if extra_parts:
        system_prompt = (system_prompt + "\n\n" + "\n\n".join(extra_parts)).strip()
    return system_prompt


async def reply_ai_answer(message: Message, status_msg: Message, text: str) -> None:
    text = (text or "")[:4000]
    try:
        await status_msg.edit_text(text)
    except Exception:
        await message.reply(text)


@router.message(IsGroupAiRequest())
async def ai_group_handler(message: Message):
    if not message.from_user:
        return

    settings = await load_group_ai_settings(message.chat.id)
    if not settings:
        return

    prefix = getattr(settings, "ai_trigger_prefix", None) or "هوشمند"
    prompt = extract_group_prompt(message, prefix)
    if not prompt:
        return

    limit = int(getattr(settings, "ai_daily_limit", 20) or 20)
    ok_quota, _used = await try_consume(message.from_user.id, limit)
    if not ok_quota:
        tmpl = getattr(settings, "ai_quota_message", None) or (
            "کوپن هوش مصنوعی‌ات تموم شده.\nتا ساعت {reset_time} صبر کن."
        )
        await message.reply(tmpl.replace("{reset_time}", reset_time_label()))
        return

    status = await message.reply("در حال تحقیق و فکر کردن...")
    base_prompt = getattr(settings, "ai_system_prompt", None) or ""
    system_prompt = await build_enriched_system_prompt(base_prompt, prompt)

    ok, result = await ask_gemini(prompt, system_prompt)
    if not ok:
        await reply_ai_answer(message, status, map_ai_error(result, settings))
        return

    await reply_ai_answer(message, status, result)


@router.message(IsPrivateAiRequest())
async def ai_private_handler(message: Message):
    if not message.from_user:
        return

    text = (message.text or "").strip()
    lower = text.lower()

    if lower.startswith("/ai"):
        prompt = text[3:].strip()
    elif lower.startswith("هوشمند"):
        prompt = text[len("هوشمند") :].strip(" \n\t:：-")
    else:
        return

    if not prompt:
        await message.reply("بعد از دستور سوالت را بنویس.\nمثال: /ai هوا امروز چطوره؟")
        return

    limit = 20
    ok_quota, _used = await try_consume(message.from_user.id, limit)
    if not ok_quota:
        await message.reply(
            f"کوپن هوش مصنوعی‌ات تموم شده.\nتا ساعت {reset_time_label()} صبر کن."
        )
        return

    status = await message.reply("در حال تحقیق و فکر کردن...")
    base_prompt = "تو یک دستیار مفید هستی. کوتاه و به فارسی جواب بده."
    system_prompt = await build_enriched_system_prompt(base_prompt, prompt)

    ok, result = await ask_gemini(prompt, system_prompt)
    if not ok:
        await reply_ai_answer(message, status, map_ai_error(result, None))
        return

    await reply_ai_answer(message, status, result)