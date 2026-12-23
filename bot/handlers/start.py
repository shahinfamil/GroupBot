import asyncio

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group, GroupSettings
from bot.filters.admin import IsAdmin
from backend.app.core.config import settings

router = Router()


async def is_owner_or_group_admin(bot, user_id: int, current_chat_id: int | None = None) -> bool:
    if user_id in settings.owner_ids_list:
        return True

    if current_chat_id:
        try:
            member = await bot.get_chat_member(current_chat_id, user_id)
            member_status = str(getattr(member, "status", "")).lower()
            if "creator" in member_status or "administrator" in member_status:
                return True
        except Exception:
            pass

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Group.chat_id))
        chat_ids = list(result.scalars().all())

    for chat_id in chat_ids:
        try:
            member = await bot.get_chat_member(chat_id, user_id)
            member_status = str(getattr(member, "status", "")).lower()
            if "creator" in member_status or "administrator" in member_status:
                return True
        except Exception:
            continue
    return False


async def is_group_owner(bot, user_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Group.chat_id))
        chat_ids = list(result.scalars().all())
    for chat_id in chat_ids:
        try:
            member = await bot.get_chat_member(chat_id, user_id)
            if getattr(member, "status", None) == "creator":
                return True
        except Exception:
            continue
    return False


def start_keyboard(bot_username: str | None = None, is_group_owner: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    if bot_username:
        rows.append([
            InlineKeyboardButton(
                text="➕ افزودن ربات به گروه",
                url=f"https://t.me/{bot_username}?startgroup=true",
            )
        ])

    if is_group_owner and settings.WEBAPP_URL:
        rows.append([
            InlineKeyboardButton(
                text="📊 باز کردن پنل مدیریت",
                web_app=WebAppInfo(url=settings.WEBAPP_URL),
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=rows)

def help_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ بازگشت", callback_data="help:back")],
    ])


def general_help_text() -> str:
    return "📘 <b>راهنمای ربات</b>\n\nیکی از گزینه‌های زیر را انتخاب کنید:"


def general_help_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="مدیریت گروه‌ها", callback_data="help:topic:management"),
            InlineKeyboardButton(text="مجازات کاربران", callback_data="help:topic:moderation"),
        ],
    ])


@router.message(CommandStart())
async def cmd_start(message: Message, bot):
    if not message.from_user:
        return

    current_chat_id = message.chat.id if message.chat.type in ("group", "supergroup") else None
    has_admin_access = await is_owner_or_group_admin(bot, message.from_user.id, current_chat_id)
    is_group_owner_access = await is_group_owner(bot, message.from_user.id)

    bot_username = None
    try:
        bot_username = (await bot.get_me()).username
    except Exception:
        bot_username = None

    if message.chat.type in ("group", "supergroup"):
        greeting = "◀️ <b>به ربات مدیریت گروه خوش آمدید</b>\n\nبرای مشاهده راهنما، در پیوی ربات /start را بزنید."
    else:
        greeting = (
            "🌹 سلام عزیز!\n\n"
            "به ربات مدیریت گروه خوش آمدید."
            "ربات را از طریق دکمه زیر در گروهتان عضو کنید و بعد از عضویت ربات را ادمین و بعد در گروه دستور /sync را تایپ کنید."
        )

    await message.answer(greeting, reply_markup=start_keyboard(bot_username, is_group_owner_access), parse_mode="HTML")


@router.message(Command("sync"))
async def sync_group(message: Message, bot):
    """همگام‌سازی گروه با پایگاه داده - فقط برای ادمین‌ها"""
    if message.chat.type not in ("group", "supergroup"):
        await message.answer("این دستور فقط در گروه قابل استفاده است.")
        return

    try:
        member = await bot.get_chat_member(message.chat.id, message.from_user.id)
        if member.status not in ("creator", "administrator"):
            await message.answer("فقط ادمین‌ها می‌توانند این گروه را همگام کنند.")
            return
    except Exception as exc:
        await message.answer(f"امکان بررسی دسترسی ادمین وجود ندارد: {exc}")
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == message.chat.id)
        )
        group = result.scalar_one_or_none()

        if group:
            group.title = message.chat.title or "بدون عنوان"
            group.username = message.chat.username
            group.is_active = True
            if group.settings is None:
                session.add(GroupSettings(group_id=group.id))
        else:
            group = Group(
                chat_id=message.chat.id,
                title=message.chat.title or "بدون عنوان",
                username=message.chat.username,
                is_active=True,
            )
            session.add(group)
            await session.flush()
            session.add(GroupSettings(group_id=group.id))

        scan_history = not group.history_imported
        scan_join_dates = not group.join_dates_imported

        await session.commit()

        if scan_history:
            from bot.userbot import scan_group_history

            asyncio.create_task(scan_group_history(message.chat.id, batch_size=500))
        if scan_join_dates:
            from bot.userbot import backfill_group_join_dates

            asyncio.create_task(backfill_group_join_dates(message.chat.id))

    await message.answer(
        f"✅ گروه با موفقیت در پنل همگام شد:\n"
        f"<b>{message.chat.title or 'بدون عنوان'}</b>\n"
        f"Chat ID: <code>{message.chat.id}</code>"
    )
