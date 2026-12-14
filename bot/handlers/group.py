import asyncio
import logging
from datetime import datetime
from html import escape

from aiogram import Router, Bot, F
from aiogram.types import ChatMemberUpdated, Message
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group, GroupSettings
from backend.app.models.member import GroupMember
from backend.app.models.moderation import Warn, ModerationLog
from backend.app.services.member_service import upsert_group_member
from bot.services.template import format_template

router = Router()
logger = logging.getLogger(__name__)


@router.my_chat_member()
async def any_my_chat_member(event: ChatMemberUpdated, bot: Bot):
    """هر تغییری در وضعیت ربات رو لاگ می‌کنه (برای دیباگ)"""
    
    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status
    chat = event.chat

    logger.info("=" * 50)
    logger.info(f"MY_CHAT_MEMBER EVENT RECEIVED")
    logger.info(f"Chat ID: {chat.id}")
    logger.info(f"Chat Title: {chat.title}")
    logger.info(f"Chat Type: {chat.type}")
    logger.info(f"Old Status: {old_status}")
    logger.info(f"New Status: {new_status}")
    logger.info("=" * 50)

    # اگر ربات عضو یا ادمین شده
    if new_status in ("member", "administrator", "creator") and old_status in ("left", "kicked"):
        logger.info(">>> Bot was ADDED to the group")

        if chat.type not in ("group", "supergroup"):
            logger.warning(f"Chat type is {chat.type}, skipping...")
            return

        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Group).where(Group.chat_id == chat.id))
            group = result.scalar_one_or_none()

            if group:
                group.is_active = True
                group.title = chat.title or "بدون عنوان"
                group.username = chat.username
                logger.info("Group re-activated in database")
            else:
                group = Group(
                    chat_id=chat.id,
                    title=chat.title or "بدون عنوان",
                    username=chat.username,
                    is_active=True
                )
                session.add(group)
                await session.flush()

                settings = GroupSettings(group_id=group.id)
                session.add(settings)
                logger.info("New group saved to database")

            if not group.history_imported:
                from bot.userbot import scan_group_history
                asyncio.create_task(scan_group_history(chat.id, batch_size=300))

            await session.commit()

    elif new_status in ("left", "kicked"):
        logger.info(">>> Bot was REMOVED from the group")


@router.message(F.migrate_to_chat_id)
async def migrate_group_to_supergroup(message):
    if message.migrate_to_chat_id:
        old_chat_id = message.chat.id
        new_chat_id = message.migrate_to_chat_id
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Group).where(Group.chat_id == old_chat_id))
            group = result.scalar_one_or_none()
            if group:
                group.chat_id = new_chat_id

                for model in (GroupMember, Warn, ModerationLog):
                    await session.execute(
                        update(model).where(model.group_chat_id == old_chat_id).values(group_chat_id=new_chat_id)
                    )
                await session.commit()


@router.chat_member()
async def on_chat_member_updated(event: ChatMemberUpdated, bot: Bot):
    """ثبت ورود/خروج اعضا، ارسال خوش‌آمدگویی و اصلاح وضعیت آن‌ها."""
    chat = event.chat
    if chat.type not in ("group", "supergroup"):
        return

    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    logger.info("CHAT_MEMBER old=%s new=%s chat=%s", old_status, new_status, chat.id)

    if new_status in ("member", "administrator", "creator"):
        if old_status in ("member", "administrator", "creator"):
            return

        user = event.new_chat_member.user
        if user.is_bot:
            return

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group)
                .options(selectinload(Group.settings))
                .where(Group.chat_id == chat.id)
            )
            group = result.scalar_one_or_none()

            member = await upsert_group_member(session, chat.id, user, role=new_status, status="active")

            custom_title = str(getattr(event.new_chat_member, "custom_title", "") or "").strip()
            if member:
                member.member_tag = custom_title or member.member_tag

            if member:
                member.joined_at = datetime.now(member.joined_at.tzinfo) if member.joined_at.tzinfo else datetime.now()
                await session.commit()

            settings = group.settings if group else None

    elif new_status in ("left", "kicked") and old_status not in ("left", "kicked"):
        user = event.old_chat_member.user
        if user.is_bot:
            return

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group)
                .options(selectinload(Group.settings))
                .where(Group.chat_id == chat.id)
            )
            group = result.scalar_one_or_none()

            result = await session.execute(
                select(GroupMember).where(
                    GroupMember.group_chat_id == chat.id,
                    GroupMember.user_telegram_id == user.id,
                )
            )
            member = result.scalar_one_or_none()
            if member:
                # Telegram reports a ban as a member removal too. Do not overwrite
                # an explicit ban with kicked/left; this keeps unban available in the panel.
                if member.status not in ("banned", "kicked"):
                    member.status = "kicked" if new_status == "kicked" else "left"
                    await session.commit()

            settings = group.settings if group else None


@router.message(F.new_chat_members)
async def delete_join_service_message(message: Message, bot: Bot):
    """پیام خوش‌آمدگویی را ارسال و پیام سیستمی ورود را حذف می‌کند."""
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group).options(selectinload(Group.settings)).where(Group.chat_id == message.chat.id)
            )
            group = result.scalar_one_or_none()
            settings = group.settings if group else None

        if settings and settings.welcome_enabled:
            member_count = await bot.get_chat_member_count(message.chat.id)
            for user in message.new_chat_members:
                if user.is_bot:
                    continue
                plain_name = " ".join(part for part in (user.first_name, user.last_name) if part) or "کاربر"
                mention = f'<a href="tg://user?id={user.id}">{escape(plain_name)}</a>'
                text = format_template(
                    settings.welcome_message or "سلام {name} عزیز 👋\nبه گروه {group_name} خوش اومدی!",
                    name=plain_name,
                    mention_name=mention,
                    username=user.username or "",
                    user_id=user.id,
                    group_title=message.chat.title or "گروه",
                    member_count=member_count,
                    group_chat_id=message.chat.id,
                )
                welcome = await bot.send_message(message.chat.id, text, parse_mode="HTML")
                if settings.welcome_delete_after:
                    async def delete_welcome_message(sent_message=welcome):
                        await asyncio.sleep(settings.welcome_delete_after)
                        try:
                            await bot.delete_message(message.chat.id, sent_message.message_id)
                        except Exception:
                            pass
                    asyncio.create_task(delete_welcome_message())
    except Exception as exc:
        logger.error("Failed to send welcome message: %s", exc)

    try:
        await message.delete()
    except Exception as exc:
        logger.warning("Failed to delete join service message: %s", exc)


@router.message(F.left_chat_member)
async def delete_left_service_message(message: Message, bot: Bot):
    """پیام خداحافظی را ارسال و پیام سیستمی خروج را حذف می‌کند."""
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group).options(selectinload(Group.settings)).where(Group.chat_id == message.chat.id)
            )
            group = result.scalar_one_or_none()
            settings = group.settings if group else None

        user = message.left_chat_member
        member_result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.user_telegram_id == user.id,
            )
        )
        member = member_result.scalar_one_or_none()
        is_banned = bool(member and member.status == "banned")

        if not is_banned and not user.is_bot and settings and settings.goodbye_enabled:
            plain_name = " ".join(part for part in (user.first_name, user.last_name) if part) or "کاربر"
            mention = f'<a href="tg://user?id={user.id}">{escape(plain_name)}</a>'
            text = format_template(
                settings.goodbye_message or "{name} از گروه {group_name} خارج شد.",
                name=plain_name,
                mention_name=mention,
                username=user.username or "",
                user_id=user.id,
                group_title=message.chat.title or "گروه",
                group_chat_id=message.chat.id,
            )
            await bot.send_message(message.chat.id, text, parse_mode="HTML")
    except Exception as exc:
        logger.error("Failed to send goodbye message: %s", exc)

    try:
        await message.delete()
    except Exception as exc:
        logger.warning("Failed to delete left service message: %s", exc)