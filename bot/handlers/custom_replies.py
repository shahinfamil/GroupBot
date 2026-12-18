import json
import logging
import re

from aiogram import Bot, F, Router
from aiogram.filters import Filter
from aiogram.types import Message, ReactionTypeEmoji
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember

router = Router()
logger = logging.getLogger(__name__)


def normalize(text: str) -> str:
    return " ".join((text or "").strip().lower().replace("‌", " ").split())


def custom_trigger_matches(triggers: str, text: str, prefix_match: bool) -> bool:
    normalized_triggers = (normalize(trigger) for trigger in triggers.splitlines())
    if prefix_match:
        return any(
            trigger
            and re.match(rf"^{re.escape(trigger)}(?!\w)", text) is not None
            for trigger in normalized_triggers
        )
    return any(
        trigger
        and re.search(rf"(?<!\w){re.escape(trigger)}(?!\w)", text) is not None
        for trigger in normalized_triggers
    )


async def load_custom_rules(chat_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()

    settings = group.settings if group else None
    if not settings or not getattr(settings, "custom_replies_enabled", False):
        return None, []

    try:
        rules = json.loads(getattr(settings, "custom_replies", "[]") or "[]")
    except (json.JSONDecodeError, TypeError):
        rules = []

    return settings, rules if isinstance(rules, list) else []


async def message_matches_custom_reply(message: Message, bot: Bot) -> bool:
    if not message.text or not message.from_user:
        return False

    settings, rules = await load_custom_rules(message.chat.id)
    if not settings:
        return False
    text = normalize(message.text)
    prefix_match = bool(getattr(settings, "custom_replies_prefix_match", False))

    bot_id = None
    try:
        bot_id = (await bot.get_me()).id
    except Exception:
        pass

    for rule in rules:
        triggers = str(rule.get("triggers", "") or "")
        reply = str(rule.get("reply", "") or "").strip()
        reaction = str(rule.get("reaction", "") or "").strip()
        require_reply = bool(rule.get("require_reply", False))
        if not triggers or (not reply and not reaction):
            continue

        matched = custom_trigger_matches(triggers, text, prefix_match)
        if not matched:
            continue

        if require_reply:
            replied = message.reply_to_message
            if not replied or not replied.from_user:
                continue
            if bot_id is not None:
                if replied.from_user.id != bot_id:
                    continue
            elif not replied.from_user.is_bot:
                continue

        return True

    return False


async def apply_custom_reply(message: Message, bot: Bot) -> bool:
    settings, rules = await load_custom_rules(message.chat.id)
    if not settings or not rules:
        return False

    text = normalize(message.text or "")
    prefix_match = bool(getattr(settings, "custom_replies_prefix_match", False))

    for rule in rules:
        triggers = str(rule.get("triggers", "") or "")
        reply = str(rule.get("reply", "") or "").strip()
        reaction = str(rule.get("reaction", "") or "").strip()
        require_reply = bool(rule.get("require_reply", False))

        if not triggers or (not reply and not reaction):
            continue

        matched = custom_trigger_matches(triggers, text, prefix_match)
        if not matched:
            continue

        if require_reply:
            replied = message.reply_to_message
            if not replied or not replied.from_user:
                continue

            try:
                bot_me = await bot.get_me()
                bot_id = bot_me.id
            except Exception:
                bot_id = None

            replied_user = replied.from_user
            target_is_bot = (replied_user.id == bot_id) if bot_id is not None else replied_user.is_bot
            if not target_is_bot:
                continue

        try:
            if reaction:
                await bot.set_message_reaction(
                    chat_id=message.chat.id,
                    message_id=message.message_id,
                    reaction=[ReactionTypeEmoji(emoji=reaction)],
                )
        except Exception:
            pass

        if not reply:
            return True

        tag_reply = reply
        async with AsyncSessionLocal() as session:
            member_result = await session.execute(
                select(GroupMember).where(
                    GroupMember.group_chat_id == message.chat.id,
                    GroupMember.user_telegram_id == message.from_user.id,
                )
            )
            sender_member = member_result.scalar_one_or_none()

        member_tag = (sender_member.member_tag or "").strip() if sender_member else ""

        async def resolve_tag(user_id: int, stored_tag: str = "") -> str:
            resolved = (stored_tag or "").strip()
            if resolved:
                return resolved

            try:
                chat_member = await bot.get_chat_member(message.chat.id, user_id)
                resolved = str(getattr(chat_member, "tag", "") or "").strip()
                if not resolved:
                    resolved = str(getattr(chat_member, "custom_title", "") or "").strip()

                if resolved:
                    async with AsyncSessionLocal() as session:
                        result = await session.execute(
                            select(GroupMember).where(
                                GroupMember.group_chat_id == message.chat.id,
                                GroupMember.user_telegram_id == user_id,
                            )
                        )
                        db_member = result.scalar_one_or_none()
                        if db_member:
                            db_member.member_tag = resolved
                            await session.commit()
                return resolved
            except Exception:
                return ""

        member_tag = await resolve_tag(message.from_user.id, member_tag)

        target_tag = ""
        if message.reply_to_message and message.reply_to_message.from_user:
            target_user_id = message.reply_to_message.from_user.id
            async with AsyncSessionLocal() as session:
                target_result = await session.execute(
                    select(GroupMember).where(
                        GroupMember.group_chat_id == message.chat.id,
                        GroupMember.user_telegram_id == target_user_id,
                    )
                )
                target_member = target_result.scalar_one_or_none()
            target_tag = await resolve_tag(
                target_user_id,
                (target_member.member_tag or "").strip() if target_member else "",
            )

        member_tag = (member_tag or "").strip()
        target_tag = (target_tag or "").strip()
        username = f"@{message.from_user.username}" if message.from_user.username else ""

        tag_reply = (
            tag_reply
            .replace("{tag}", member_tag)
            .replace("{target_tag}", target_tag)
            .replace("{name}", message.from_user.full_name or "")
            .replace("{username}", username)
            .replace("{id}", str(message.from_user.id))
        )

        tag_reply = "\n".join(
            line.rstrip()
            for line in tag_reply.splitlines()
            if line.strip()
        ).strip()

        tag_reply = tag_reply.replace("بدون تگ", "")

        await message.reply(tag_reply)
        return True

    return False


class IsMemberTagCommand(Filter):
    async def __call__(self, message: Message) -> bool:
        if not message.text:
            return False
        text = message.text.strip().lower()
        return (
            text.startswith("/تگ")
            or text.startswith("تگ ")
            or text.startswith("tag ")
            or text.startswith("حذف تگ")
            or text.startswith("/حذف_تگ")
        )


@router.message(F.chat.type.in_({"group", "supergroup"}), IsMemberTagCommand())
async def set_member_tag(message: Message, bot: Bot):
    if not message.text or not message.from_user:
        return

    text = message.text.strip()
    lowered = text.lower()
    is_tag_command = (
        lowered.startswith("/تگ")
        or lowered.startswith("تگ ")
        or lowered.startswith("tag ")
    )
    is_remove_command = (
        lowered.startswith("حذف تگ")
        or lowered.startswith("/حذف_تگ")
    )
    if not is_tag_command and not is_remove_command:
        return

    try:
        sender = await bot.get_chat_member(message.chat.id, message.from_user.id)
        is_admin = sender.status in ("creator", "administrator")
        can_manage_tags = is_admin and (
            sender.status == "creator" or getattr(sender, "can_manage_tags", False)
        )
    except Exception:
        is_admin = False
        can_manage_tags = False

    if not is_admin:
        await message.reply("فقط ادمین‌ها می‌توانند تگ اعضا را تنظیم کنند.")
        return

    if not can_manage_tags:
        await message.reply("این ادمین اجازه مدیریت تگ‌ها را ندارد.")
        return

    replied = message.reply_to_message
    if not replied or not replied.from_user:
        await message.reply("دستور را باید روی پیام عضو موردنظر ریپلای کنید.")
        return

    target = replied.from_user
    if target.is_bot:
        await message.reply("برای ربات نمی‌توان تگ عضو تنظیم کرد.")
        return

    if is_remove_command:
        tag = None
    else:
        tag = (
            text.replace("/تگ", "", 1)
            .replace("تگ", "", 1)
            .replace("tag", "", 1)
            .strip()
        )

    if tag is not None:
        if not tag:
            await message.reply("نام تگ را بعد از دستور وارد کنید، مثلاً: تگ طراح")
            return
        if len(tag) > 16:
            await message.reply("طول تگ حداکثر ۱۶ حرف مجاز است.")
            return

    try:
        await bot.set_chat_member_tag(message.chat.id, target.id, tag=tag)
    except Exception as exc:
        await message.reply("ثبت تگ در تلگرام انجام نشد.")
        logger.warning("set_chat_member_tag failed: %s", exc)
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.user_telegram_id == target.id,
            )
        )
        member = result.scalar_one_or_none()
        if member:
            member.member_tag = tag
            await session.commit()

    await message.reply("تگ عضو حذف شد." if tag is None else f"تگ عضو روی «{tag}» تنظیم شد.")


@router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def custom_reply_fallback(message: Message, bot: Bot):
    if not message.from_user or message.from_user.is_bot:
        return
    print(f"[CUSTOM] text={message.text!r}", flush=True)
    result = await apply_custom_reply(message, bot)
    print(f"[CUSTOM] result={result}", flush=True)