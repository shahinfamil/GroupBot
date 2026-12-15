from aiogram import Router, F, Bot
from aiogram.types import Message, ChatPermissions, CallbackQuery
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from datetime import datetime, timedelta, timezone
from html import escape
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group, GroupSettings
from backend.app.models.moderation import Warn, ModerationLog
from backend.app.models.member import GroupMember
from backend.app.services.member_service import upsert_group_member
from bot.middlewares.enforce import clear_antiflood_member_state

router = Router()

persian_digits = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def normalize_command_text(text: str | None) -> str:
    if not text:
        return ""
    normalized = text.strip().lower()
    if normalized.startswith("/"):
        normalized = normalized[1:].strip()
    return normalized


def command_aliases(value: str | None) -> list[str]:
    if not value:
        return []
    import re
    aliases = re.split(r"[\n,،]+", value)
    return list(dict.fromkeys(
        normalize_command_text(alias)
        for alias in aliases
        if normalize_command_text(alias)
    ))


def extract_reply_command(text: str | None, settings: GroupSettings | None = None) -> tuple[str | None, str | None]:
    normalized = normalize_command_text(text)
    if not normalized:
        return None, None

    command_map = {
        "warn": [*command_aliases(settings.reply_warn_command if settings else None), "اخطار", "warn"],
        "mute": [*command_aliases(settings.reply_mute_command if settings else None), "سکوت", "mute"],
        "unmute": [*command_aliases(settings.reply_unmute_command if settings else None), "رفع سکوت", "unmute"],
        "kick": [*command_aliases(settings.reply_kick_command if settings else None), "اخراج", "kick"],
        "ban": [*command_aliases(settings.reply_ban_command if settings else None), "بن", "سیک", "ban"],
        "unban": [*command_aliases(settings.reply_unban_command if settings else None), "رفع مسدودی", "رفع بن", "unban"],
    }

    for action, candidates in command_map.items():
        for candidate in dict.fromkeys(candidate for candidate in candidates if candidate):
            if normalized == candidate:
                return action, None
            if normalized.startswith(candidate + " "):
                reason = normalized[len(candidate):].strip()
                return action, reason or None
    return None, None


def format_moderation_message(template: str | None, mention: str, **values: object) -> str:
    text = template or "کاربر ({mention})"
    try:
        return text.format(mention=mention, **values)
    except (KeyError, ValueError):
        return text.replace("{mention}", mention)

from aiogram.filters import Filter

class IsModerationCommand(Filter):
    KEYWORDS = {
        "اخطار", "warn", "سکوت", "mute", "رفع سکوت", "unmute",
        "اخراج", "kick", "بن", "سیک", "ban", "رفع مسدودی", "رفع بن", "unban",
    }

    async def __call__(self, message: Message, group_settings: GroupSettings | None = None) -> bool:
        if not message.text:
            return False

        text = normalize_command_text(message.text)
        if any(text == keyword or text.startswith(keyword + " ") for keyword in self.KEYWORDS):
            return True

        if group_settings:
            custom_aliases: set[str] = set()
            for field in (
                "reply_warn_command", "reply_mute_command", "reply_unmute_command",
                "reply_kick_command", "reply_ban_command", "reply_unban_command",
            ):
                custom_aliases.update(command_aliases(getattr(group_settings, field, None)))

            return any(
                text == alias or text.startswith(alias + " ")
                for alias in custom_aliases
            )

        return False

@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsModerationCommand(),
)
async def reply_moderation(message: Message, bot: Bot):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == message.chat.id, Group.is_active == True)
        )
        group = result.scalar_one_or_none()
        settings = group.settings if group else None

    if not settings or not settings.reply_commands_enabled:
        return

    command, reason = extract_reply_command(message.text, settings)
    if not command:
        return

    # بررسی دسترسی ادمین
    try:
        admin = await bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return

    if admin.status not in ("creator", "administrator"):
        await message.reply("فقط ادمین‌ها و صاحب گروه می‌توانند از این دستورات استفاده کنند.")
        return

    if admin.status == "administrator" and not getattr(admin, "can_restrict_members", False):
        await message.reply("شما دسترسی محدود کردن یا بن کردن اعضا را ندارید.")
        return

    target = None
    target_id = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        target_id = target.id
    else:
        target_id, target_username, target_reason = extract_target(message.text or "", command)
        if target_username:
            try:
                async with AsyncSessionLocal() as username_session:
                    member = (await username_session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == message.chat.id,
                            GroupMember.username.in_([target_username, f"@{target_username}"]),
                        )
                    )).scalar_one_or_none()

                if member:
                    target_id = member.user_telegram_id
                    target_member_info = await bot.get_chat_member(message.chat.id, target_id)
                    target = target_member_info.user
                else:
                    target_chat = await bot.get_chat(f"@{target_username}")
                    target_id = getattr(target_chat, "id", None)
                    target_member_info = await bot.get_chat_member(message.chat.id, target_id)
                    target = target_member_info.user

                if target_reason:
                    reason = target_reason
            except Exception:
                await message.reply(f"کاربر @{target_username} در گروه پیدا نشد.")
                return
        elif target_id:
            try:
                target_member_info = await bot.get_chat_member(message.chat.id, target_id)
                target = target_member_info.user
                if target_reason:
                    reason = target_reason
            except Exception:
                await message.reply("کاربر با این آیدی در گروه پیدا نشد.")
                return

    if not target or not target_id:
        await message.reply("کاربری برای تنبیه پیدا نشد. روی پیام کاربر Reply کنید یا آیدی را در دستور بنویسید.")
        return

    if target_id == message.from_user.id:
        await message.reply("نمی‌توانید روی خودتان دستور اجرا کنید.")
        return

    try:
        target_member = await bot.get_chat_member(message.chat.id, target_id)
        if target_member.status in ("creator", "administrator"):
            await message.reply("برای ادمین‌ها و صاحب گروه نمی‌توان تنبیه اعمال کرد.")
            return
    except Exception:
        await message.reply("اطلاعات کاربر هدف قابل دریافت نیست.")
        return

    chat_id = message.chat.id
    user_id = target_id
    admin_id = message.from_user.id

    try:
        if command == "warn":
            async with AsyncSessionLocal() as session:
                # تنظیمات گروه
                result = await session.execute(
                    select(Group)
                    .options(selectinload(Group.settings))
                    .where(Group.chat_id == chat_id, Group.is_active == True)
                )
                group = result.scalar_one_or_none()
                settings = group.settings if group else None
                warn_limit = settings.warn_limit if settings and settings.warn_limit else 3

                member = await upsert_group_member(session, chat_id, target)
                if not member:
                    await message.reply("خطا در پیدا کردن اطلاعات کاربر.")
                    return

                member.warn_count = (member.warn_count or 0) + 1
                current_warns = member.warn_count
                reached_limit = current_warns >= warn_limit

                if reached_limit:
                    now = datetime.now(timezone.utc)
                    member.status = "muted"
                    member.muted_until = now + timedelta(minutes=60)
                    member.warn_reset_at = now + timedelta(minutes=60)

                session.add(Warn(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    reason=None,
                ))
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action="warn",
                    reason=reason,
                ))
                await session.commit()

            mention = target.mention_html()
            warning_text = format_moderation_message(
                settings.reply_warn_message if settings else None,
                mention,
                warn_count=str(current_warns).translate(persian_digits),
                warn_limit=str(warn_limit).translate(persian_digits),
            )

            if reached_limit:
                from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
                keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔇 سکوت ۱ ساعته", callback_data=f"warn_action:mute:{chat_id}:{user_id}")],
                    [InlineKeyboardButton(text="🚫 سیک", callback_data=f"warn_action:ban:{chat_id}:{user_id}")],
                    [InlineKeyboardButton(text="✅ بخشش", callback_data=f"warn_action:pardon:{chat_id}:{user_id}")],
                ])
                await message.reply(
                    f"{warning_text}\n⚠️ به حد نصاب اخطار رسیده است. برای مجازات یکی از گزینه‌ها را انتخاب کنید:",
                    reply_markup=keyboard,
                )
            else:
                await message.reply(warning_text)

        elif command == "mute":
            mute_duration = parse_mute_duration(reason)
            muted_until = datetime.now(timezone.utc) + timedelta(minutes=mute_duration) if mute_duration else None

            await bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=user_id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=muted_until,
            )
            async with AsyncSessionLocal() as session:
                member = await upsert_group_member(session, chat_id, target)
                if member:
                    member.status = "muted"
                    member.muted_until = muted_until
                    member.warn_reset_at = muted_until
                    await session.commit()
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action="mute",
                    reason=None if mute_duration else reason,
                ))
                await session.commit()

            duration_label = f"{mute_duration} دقیقه" if mute_duration else "دائمی"
            text = format_moderation_message(
                settings.reply_mute_message,
                target.mention_html(),
                reason="",
                duration=duration_label,
                duration_minutes=str(mute_duration) if mute_duration else "",
            )
            await message.reply(text)

        elif command == "unmute":
            await bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=user_id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True,
                ),
            )
            clear_antiflood_member_state(chat_id, user_id)
            
            async with AsyncSessionLocal() as session:
                member = await upsert_group_member(session, chat_id, target)
                if member:
                    member.status = "active"
                    member.warn_count = 0
                    member.muted_until = None
                    member.warn_reset_at = None
                    await session.commit()
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action="unmute",
                ))
                await session.commit()

            text = format_moderation_message(
                settings.reply_unmute_message,
                target.mention_html(),
                reason=reason or "",
            )
            await message.reply(text)

        elif command == "kick":
            await bot.ban_chat_member(chat_id, user_id)
            await bot.unban_chat_member(chat_id, user_id)

            async with AsyncSessionLocal() as session:
                member = await upsert_group_member(session, chat_id, target)
                if member:
                    member.status = "kicked"
                    await session.commit()
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action="kick",
                    reason=reason,
                ))
                await session.commit()

            text = format_moderation_message(
                settings.reply_kick_message,
                target.mention_html(),
                reason=reason or "",
            )
            await message.reply(text)

        elif command == "ban":
            action = "ban"

            async with AsyncSessionLocal() as session:
                member = await upsert_group_member(session, chat_id, target)
                if member:
                    member.status = "banned"
                    await session.commit()

            await bot.ban_chat_member(chat_id, user_id)

            async with AsyncSessionLocal() as session:
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action=action,
                    reason=reason,
                ))
                await session.commit()

            text = format_moderation_message(
                settings.reply_ban_message,
                target.mention_html(),
                reason=reason or "",
            )
            await message.reply(text)

        elif command == "unban":
            await bot.unban_chat_member(chat_id=chat_id, user_id=user_id)

            async with AsyncSessionLocal() as session:
                member = await upsert_group_member(session, chat_id, target)
                if member:
                    member.status = "active"
                    await session.commit()
                session.add(ModerationLog(
                    group_chat_id=chat_id,
                    user_telegram_id=user_id,
                    admin_telegram_id=admin_id,
                    action="unban",
                    reason=reason,
                ))
                await session.commit()

            text = format_moderation_message(
                settings.reply_unban_message,
                target.mention_html(),
                reason=reason or "",
            )
            await message.reply(text)

    except TelegramForbiddenError:
        await message.reply("ربات دسترسی لازم را ندارد. ربات را ادمین کنید و دسترسی Ban Users را بدهید.")
    except TelegramBadRequest as e:
        await message.reply(f"خطا:\n<code>{e}</code>")
    except Exception as e:
        await message.reply(f"خطای ناشناخته:\n<code>{e}</code>")


@router.callback_query(F.data.startswith("warn_action:"))
async def handle_warn_action(callback: CallbackQuery, bot: Bot):
    try:
        _, action, chat_id_text, user_id_text = callback.data.split(":", 3)
        chat_id = int(chat_id_text)
        user_id = int(user_id_text)
    except (AttributeError, ValueError):
        await callback.answer("اطلاعات انتخاب نامعتبر است.", show_alert=True)
        return

    try:
        admin = await bot.get_chat_member(chat_id, callback.from_user.id)
        if admin.status not in ("creator", "administrator"):
            await callback.answer("فقط ادمین‌ها می‌توانند انتخاب کنند.", show_alert=True)
            return
    except Exception:
        await callback.answer("امکان بررسی دسترسی وجود ندارد.", show_alert=True)
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == chat_id,
                GroupMember.user_telegram_id == user_id,
            )
        )
        member = result.scalar_one_or_none()

        group_result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = group_result.scalar_one_or_none()
        settings = group.settings if group else None

        if member:
            plain_name = " ".join(part for part in (member.first_name, member.last_name) if part) or "کاربر"
            mention = f'<a href="tg://user?id={user_id}">{escape(plain_name)}</a>'
        else:
            mention = f'<a href="tg://user?id={user_id}">کاربر</a>'

        try:
            if action == "mute":
                muted_until = datetime.now(timezone.utc) + timedelta(hours=1)
                await bot.restrict_chat_member(
                    chat_id,
                    user_id,
                    permissions=ChatPermissions(can_send_messages=False),
                    until_date=muted_until,
                )
                if member:
                    member.status = "muted"
                    member.muted_until = muted_until
                    member.warn_reset_at = muted_until
                    await session.commit()
                template = settings.reply_mute_message if settings else None
                result_text = format_moderation_message(template, mention, reason="انتخاب پس از رسیدن به حد اخطار")

            elif action == "ban":
                await bot.ban_chat_member(chat_id, user_id)
                if member:
                    member.status = "banned"
                    member.warn_count = 0
                template = settings.reply_ban_message if settings else None
                result_text = format_moderation_message(template, mention, reason="انتخاب پس از رسیدن به حد اخطار")

            elif action == "pardon":
                await bot.restrict_chat_member(
                    chat_id,
                    user_id,
                    permissions=ChatPermissions(
                        can_send_messages=True,
                        can_send_media_messages=True,
                        can_send_other_messages=True,
                        can_add_web_page_previews=True,
                    ),
                )
                clear_antiflood_member_state(chat_id, user_id)
                
                if member:
                    member.status = "active"
                    member.warn_count = 0
                    member.muted_until = None
                    member.warn_reset_at = None
                template = settings.reply_pardon_message if settings else None
                result_text = format_moderation_message(template, mention, reason="انتخاب پس از رسیدن به حد اخطار")

            else:
                await callback.answer("عمل نامعتبر است.", show_alert=True)
                return

            session.add(ModerationLog(
                group_chat_id=chat_id,
                user_telegram_id=user_id,
                admin_telegram_id=callback.from_user.id,
                action=action,
                reason="انتخاب پس از رسیدن به حد اخطار",
            ))
            await session.commit()
        except Exception as exc:
            await callback.answer(f"خطا در اجرای انتخاب: {exc}", show_alert=True)
            return

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(result_text, parse_mode="HTML")
    await callback.answer("انتخاب انجام شد.")

def parse_mute_duration(value: str | None) -> int | None:
    if not value:
        return None

    translated = value.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))

    import re
    match = re.match(r"^(\d+)\s*(?:دقیقه|minute|min)?\s*$", translated)
    if not match:
        return None

    duration = int(match.group(1))
    if 1 <= duration <= 525600:
        return duration
    return None

def extract_target(text: str, command: str) -> tuple[int | None, str | None, str | None]:
    import re

    normalized = text.strip()

    id_match = re.search(r"(?<!\d)(\d{5,20})(?!\d)", normalized)
    if id_match:
        target_id = int(id_match.group(1))
        remainder = re.sub(r"^\S+\s*", "", normalized, count=1)
        remainder = re.sub(r"(?<!\d)\d{5,20}(?!\d)", "", remainder, count=1).strip(" ,:-")
        return target_id, None, remainder or None

    username_match = re.search(r"(?:^|\s)@([A-Za-z0-9_]{5,32})(?=$|\s)", normalized)
    if not username_match:
        username_match = re.search(rf"(?:^|\s){re.escape(command)}\s+([A-Za-z][A-Za-z0-9_]{{4,31}})(?=$|\s)", normalized, re.IGNORECASE)

    if username_match:
        username = username_match.group(1)
        remainder = re.sub(r"^\S+\s*", "", normalized, count=1)
        remainder = remainder.replace(f"@{username}", "", 1).strip(" ,:-")
        return None, username, remainder or None

    return None, None, None