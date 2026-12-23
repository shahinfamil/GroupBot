import asyncio
import logging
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
    logger.info("MY_CHAT_MEMBER EVENT RECEIVED")
    logger.info("Chat ID: %s", chat.id)
    logger.info("Chat Title: %s", chat.title)
    logger.info("Chat Type: %s", chat.type)
    logger.info("Old Status: %s", old_status)
    logger.info("New Status: %s", new_status)
    logger.info("=" * 50)

    if new_status in ("member", "administrator", "creator") and old_status in ("left", "kicked"):
        logger.info(">>> Bot was ADDED to the group")

        if chat.type not in ("group", "supergroup"):
            logger.warning("Chat type is %s, skipping...", chat.type)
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
                    is_active=True,
                )
                session.add(group)
                await session.flush()

                settings = GroupSettings(group_id=group.id)
                session.add(settings)
                logger.info("New group saved to database")

            scan_history = not group.history_imported
            scan_join_dates = not group.join_dates_imported

            await session.commit()

            if scan_history:
                from bot.userbot import scan_group_history

                asyncio.create_task(scan_group_history(chat.id, batch_size=300))
            if scan_join_dates:
                from bot.userbot import backfill_group_join_dates

                asyncio.create_task(backfill_group_join_dates(chat.id))

    elif new_status in ("left", "kicked"):
        logger.info(">>> Bot was REMOVED from the group")


@router.message(F.migrate_to_chat_id)
async def migrate_group_to_supergroup(message: Message):
    if not message.migrate_to_chat_id:
        return

    old_chat_id = message.chat.id
    new_chat_id = message.migrate_to_chat_id
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Group).where(Group.chat_id == old_chat_id))
        group = result.scalar_one_or_none()
        if group:
            group.chat_id = new_chat_id
            for model in (GroupMember, Warn, ModerationLog):
                await session.execute(
                    update(model)
                    .where(model.group_chat_id == old_chat_id)
                    .values(group_chat_id=new_chat_id)
                )
            await session.commit()


@router.chat_member()
async def on_chat_member_updated(event: ChatMemberUpdated, bot: Bot):
    """ثبت ورود/خروج اعضا + ارسال خوش‌آمد از chat_member."""
    chat = event.chat
    if chat.type not in ("group", "supergroup"):
        return

    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status
    logger.info("CHAT_MEMBER old=%s new=%s chat=%s", old_status, new_status, chat.id)

    # ----- ورود -----
    if new_status in ("member", "administrator", "creator"):
        if old_status in ("member", "administrator", "creator"):
            return

        user = event.new_chat_member.user
        if user.is_bot:
            return

        settings = None
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Group)
                .options(selectinload(Group.settings))
                .where(Group.chat_id == chat.id)
            )
            group = result.scalar_one_or_none()

            member = await upsert_group_member(
                session, chat.id, user, role=new_status, status="active"
            )

            custom_title = str(getattr(event.new_chat_member, "custom_title", "") or "").strip()
            if member:
                member.member_tag = custom_title or member.member_tag
                member.joined_at = event.date
                member.join_date_verified = True
                await session.commit()

            settings = group.settings if group else None

        if settings and getattr(settings, "welcome_enabled", False):
            try:
                member_count = await bot.get_chat_member_count(chat.id)
                plain_name = (
                    " ".join(part for part in (user.first_name, user.last_name) if part)
                    or "کاربر"
                )
                mention = f'<a href="tg://user?id={user.id}">{escape(plain_name)}</a>'
                text = format_template(
                    settings.welcome_message
                    or "سلام {name} عزیز 👋\nبه گروه {group_name} خوش اومدی!",
                    name=plain_name,
                    mention_name=mention,
                    username=user.username or "",
                    user_id=user.id,
                    group_title=chat.title or "گروه",
                    member_count=member_count,
                    group_chat_id=chat.id,
                )
                welcome = await bot.send_message(chat.id, text, parse_mode="HTML")
                if settings.welcome_delete_after:
                    delete_after = settings.welcome_delete_after

                    async def _delete_welcome(sent=welcome, cid=chat.id, delay=delete_after):
                        await asyncio.sleep(delay)
                        try:
                            await bot.delete_message(cid, sent.message_id)
                        except Exception:
                            pass

                    asyncio.create_task(_delete_welcome())
            except Exception as exc:
                logger.error("Failed to send welcome (chat_member): %s", exc)

    # ----- خروج -----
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
            if member and member.status not in ("banned", "kicked"):
                # بن صریح را با left/kicked overwrite نکن
                member.status = "kicked" if new_status == "kicked" else "left"
                await session.commit()

            settings = group.settings if group else None

        # خداحافظی از chat_member (قابل‌اعتمادتر از left_chat_member)
        if (
            settings
            and getattr(settings, "goodbye_enabled", False)
            and member
            and member.status != "banned"
        ):
            try:
                plain_name = (
                    " ".join(part for part in (user.first_name, user.last_name) if part)
                    or "کاربر"
                )
                mention = f'<a href="tg://user?id={user.id}">{escape(plain_name)}</a>'
                text = format_template(
                    settings.goodbye_message or "{name} از گروه {group_name} خارج شد.",
                    name=plain_name,
                    mention_name=mention,
                    username=user.username or "",
                    user_id=user.id,
                    group_title=chat.title or "گروه",
                    group_chat_id=chat.id,
                )
                await bot.send_message(chat.id, text, parse_mode="HTML")
            except Exception as exc:
                logger.error("Failed to send goodbye (chat_member): %s", exc)


@router.message(F.new_chat_members)
async def delete_join_service_message(message: Message, bot: Bot):
    """فقط حذف پیام سیستمی ورود — خوش‌آمد از chat_member فرستاده می‌شود."""
    try:
        await message.delete()
    except Exception as exc:
        logger.warning("Failed to delete join service message: %s", exc)


@router.message(F.left_chat_member)
async def delete_left_service_message(message: Message, bot: Bot):
    """فقط حذف پیام سیستمی خروج — خداحافظی از chat_member فرستاده می‌شود."""
    try:
        await message.delete()
    except Exception as exc:
        logger.warning("Failed to delete left service message: %s", exc)