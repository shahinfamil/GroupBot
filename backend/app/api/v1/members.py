from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from html import escape
from aiogram import Bot
from aiogram.types import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup
from shared.levels import calculate_level

from backend.app.api.deps import require_admin
from backend.app.core.config import settings
from backend.app.db.session import get_db
from backend.app.models.member import GroupMember
from backend.app.models.moderation import ModerationLog, Warn
from backend.app.models.group import Group, GroupSettings

from datetime import datetime, timedelta, timezone

router = APIRouter(prefix="/members", tags=["Members"])

DELETED_NAMES = {
    "deleted account",
    "deletedaccount",
    "deleted user",
    "حساب حذف‌شده",
    "حساب حذف شده",
}


def is_deleted_name(name: str | None) -> bool:
    return str(name or "").strip().lower() in DELETED_NAMES


class MemberAction(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    duration_minutes: int | None = Field(default=None, ge=0, le=525600)


class WarnAction(MemberAction):
    mute_after_limit: bool = False


async def get_member(session: AsyncSession, chat_id: int, user_id: int):
    result = await session.execute(
        select(GroupMember).where(
            GroupMember.group_chat_id == chat_id,
            GroupMember.user_telegram_id == user_id,
        )
    )
    return result.scalar_one_or_none()


def build_member_mention(member: GroupMember | None, user_id: int, bot_user=None) -> str:
    if bot_user is not None:
        try:
            if getattr(bot_user, "first_name", None):
                return bot_user.mention_html()
        except Exception:
            pass

    name = ""
    username = None

    if member is not None:
        first = (member.first_name or "").strip()
        last = (member.last_name or "").strip()
        name = f"{first} {last}".strip()
        username = member.username

    if not name:
        if username:
            name = f"@{username}"
        else:
            name = "کاربر"

    return f'<a href="tg://user?id={user_id}">{escape(name)}</a>'


def format_moderation_template(template: str | None, mention: str, **values) -> str:
    text = template or "کاربر ({mention})"
    try:
        return text.format(mention=mention, **values)
    except (KeyError, ValueError):
        return text.replace("{mention}", mention)


@router.get("/{chat_id}")
async def list_members(chat_id: int, search: str = "", db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    query = select(GroupMember).where(GroupMember.group_chat_id == chat_id).order_by(GroupMember.updated_at.desc())
    result = await db.execute(query)
    members = list(result.scalars().all())

    settings_result = await db.execute(
        select(GroupSettings).join(Group, GroupSettings.group_id == Group.id).where(Group.chat_id == chat_id)
    )
    group_settings = settings_result.scalar_one_or_none()
    warn_limit = group_settings.warn_limit if group_settings else 3

    changed = False
    async with Bot(settings.BOT_TOKEN).context() as bot:
        for member in members:
            stored_name = str(member.first_name or "").strip().lower()
            if is_deleted_name(stored_name) and member.status != "left":
                member.status = "left"
                member.first_name = "حساب حذف‌شده"
                member.username = None
                changed = True

            try:
                target_member = await bot.get_chat_member(chat_id, member.user_telegram_id)
                target_user = getattr(target_member, "user", None)
                telegram_status = getattr(target_member, "status", None)
                target_name = str(getattr(target_user, "first_name", "") or "").strip()
                target_name_l = target_name.lower()
                is_deleted = bool(getattr(target_user, "is_deleted", False)) or is_deleted_name(target_name_l)

                role = (
                    "creator"
                    if telegram_status == "creator"
                    else "administrator"
                    if telegram_status == "administrator"
                    else "member"
                )
                if member.role != role:
                    member.role = role
                    changed = True

                native_tag = str(getattr(target_member, "tag", "") or "").strip()
                custom_title = str(getattr(target_member, "custom_title", "") or "").strip()
                custom_title = native_tag or custom_title or None
                if member.member_tag != custom_title:
                    member.member_tag = custom_title
                    changed = True

                latest_log_result = await db.execute(
                    select(ModerationLog.action)
                    .where(
                        ModerationLog.group_chat_id == chat_id,
                        ModerationLog.user_telegram_id == member.user_telegram_id,
                    )
                    .order_by(ModerationLog.created_at.desc(), ModerationLog.id.desc())
                    .limit(1)
                )
                latest_action = latest_log_result.scalar_one_or_none()

                if latest_action == "ban":
                    if member.status != "banned":
                        member.status = "banned"
                        changed = True
                elif is_deleted:
                    if member.status != "left":
                        member.status = "left"
                        changed = True
                    member.first_name = "حساب حذف‌شده"
                    member.username = None
                    changed = True
                elif latest_action == "unban":
                    if telegram_status in ("kicked", "left", "banned"):
                        if member.status != "left":
                            member.status = "left"
                            changed = True
                    elif member.status in ("banned", "kicked", "left"):
                        member.status = "active"
                        changed = True
                elif member.status == "banned":
                    pass
                elif telegram_status in ("left", "kicked"):
                    if member.status != telegram_status:
                        member.status = telegram_status
                        changed = True
                elif telegram_status == "banned":
                    if member.status != "banned":
                        member.status = "banned"
                        changed = True
                elif telegram_status in ("member", "restricted", "creator", "administrator"):
                    if member.status == "left" and not is_deleted:
                        member.status = "active"
                        changed = True
                    if target_name and not is_deleted_name(target_name_l):
                        if member.first_name != target_name:
                            member.first_name = target_name
                            changed = True
                        last_name = getattr(target_user, "last_name", None)
                        if last_name is not None and member.last_name != last_name:
                            member.last_name = last_name
                            changed = True
                    uname = getattr(target_user, "username", None)
                    if uname and member.username != uname:
                        member.username = uname
                        changed = True

            except Exception as exc:
                error_text = str(exc).upper()
                latest_log_result = await db.execute(
                    select(ModerationLog.action)
                    .where(
                        ModerationLog.group_chat_id == chat_id,
                        ModerationLog.user_telegram_id == member.user_telegram_id,
                    )
                    .order_by(ModerationLog.created_at.desc(), ModerationLog.id.desc())
                    .limit(1)
                )
                latest_action = latest_log_result.scalar_one_or_none()

                if latest_action == "ban":
                    if member.status != "banned":
                        member.status = "banned"
                        changed = True
                elif any(
                    m in error_text
                    for m in (
                        "USER_DEACTIVATED",
                        "USER_ID_INVALID",
                        "PEER_ID_INVALID",
                    )
                ):
                    if member.status != "left":
                        member.status = "left"
                        changed = True
                    member.first_name = "حساب حذف‌شده"
                    member.username = None
                    changed = True
                elif any(
                    m in error_text
                    for m in ("USER_NOT_PARTICIPANT", "CHAT_MEMBER_NOT_FOUND")
                ):
                    if latest_action != "unban" and member.status not in ("left", "kicked", "banned"):
                        member.status = "left"
                        changed = True

    now = datetime.now(timezone.utc)
    warning_changed = False
    for member in members:
        if member.status in ("left", "kicked", "banned"):
            continue
        if member.warn_reset_at and member.warn_reset_at <= now:
            member.warn_count = 0
            member.status = "active"
            member.warn_reset_at = None
            member.muted_until = None
            warning_changed = True
        elif member.warn_count >= warn_limit:
            member.status = "muted"
            warning_changed = True
    if changed or warning_changed:
        await db.commit()

    if search:
        search = search.strip().lower()
        members = [
            member
            for member in members
            if search in (member.username or "").lower()
            or search in (member.first_name or "").lower()
            or search in (member.last_name or "").lower()
            or search in str(member.user_telegram_id)
        ]

    response_rows = []
    for member in members:
        points = getattr(member, "points", 0) or 0
        total_messages = (getattr(member, "historical_message_count", 0) or 0) + (
            getattr(member, "message_count", 0) or 0
        )
        level, _, _, _, _ = calculate_level(
            total_messages,
            points,
            getattr(group_settings, "level_names", None),
            getattr(group_settings, "level_thresholds", None),
        )
        deleted = is_deleted_name(member.first_name)
        status = "left" if deleted else member.status
        response_rows.append(
            {
                "id": member.id,
                "telegram_id": member.user_telegram_id,
                "username": None if deleted else member.username,
                "first_name": "حساب حذف‌شده" if deleted else member.first_name,
                "last_name": None if deleted else member.last_name,
                "role": member.role,
                "status": status,
                "warn_count": member.warn_count,
                "points": points,
                "daily_points": getattr(member, "daily_points", 0) or 0,
                "message_count": total_messages,
                "level": level,
                "joined_at": member.joined_at,
                "join_date_verified": member.join_date_verified,
                "deleted": deleted,
                "member_tag": member.member_tag,
            }
        )
    return response_rows


@router.post("/{chat_id}/{user_id}/warn")
async def warn_member(chat_id: int, user_id: int, data: WarnAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")
    if member.role == "administrator":
        raise HTTPException(403, "برای ادمین‌ها اخطار ثبت نمی‌شود")

    group_result = await db.execute(
        select(GroupSettings).join(Group, GroupSettings.group_id == Group.id).where(Group.chat_id == chat_id)
    )
    group_settings = group_result.scalar_one_or_none()
    warn_limit = group_settings.warn_limit if group_settings else 3

    now = datetime.now(timezone.utc)
    member.warn_count += 1
    reached_limit = member.warn_count >= warn_limit

    if reached_limit:
        member.status = "muted"
        member.muted_until = now + timedelta(minutes=60)
        member.warn_reset_at = now + timedelta(minutes=60)

    db.add(Warn(group_chat_id=chat_id, user_telegram_id=user_id, admin_telegram_id=0, reason=data.reason))
    db.add(ModerationLog(group_chat_id=chat_id, user_telegram_id=user_id, admin_telegram_id=0, action="warn", reason=data.reason))
    await db.commit()

    persian_digits = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

    async with Bot(settings.BOT_TOKEN).context() as bot:
        try:
            target_member = await bot.get_chat_member(chat_id, user_id)
            mention = build_member_mention(member, user_id, target_member.user)
        except Exception:
            mention = build_member_mention(member, user_id)

        warning_text = format_moderation_template(
            group_settings.reply_warn_message if group_settings else None,
            mention,
            warn_count=str(member.warn_count).translate(persian_digits),
            warn_limit=str(warn_limit).translate(persian_digits),
            reason=data.reason or "",
        )

        if reached_limit:
            try:
                chat_info = await bot.get_chat(chat_id)
                if chat_info.type == "supergroup":
                    await bot.restrict_chat_member(
                        chat_id,
                        user_id,
                        permissions=ChatPermissions(can_send_messages=False),
                        until_date=member.muted_until,
                    )
                    member.status = "muted"
                else:
                    print(f"[WARN MUTE SKIPPED] chat={chat_id} is {chat_info.type}; supergroup required")
            except Exception as exc:
                print(f"[WARN MUTE FAILED] chat={chat_id} user={user_id}: {exc}")

        await db.commit()
        if reached_limit:
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔇 سکوت ۱ ساعته", callback_data=f"warn_action:mute:{chat_id}:{user_id}")],
                    [InlineKeyboardButton(text="🚫 سیک", callback_data=f"warn_action:ban:{chat_id}:{user_id}")],
                    [InlineKeyboardButton(text="✅ بخشش", callback_data=f"warn_action:pardon:{chat_id}:{user_id}")],
                ]
            )
            await bot.send_message(
                chat_id,
                f"{warning_text}\n⚠️ به حد نصاب اخطار رسیده است. برای مجازات یکی از گزینه‌ها را انتخاب کنید:",
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        else:
            await bot.send_message(chat_id, warning_text, parse_mode="HTML")

    return {
        "message": "اخطار ثبت شد",
        "warn_count": member.warn_count,
        "warn_limit": warn_limit,
        "muted_for_minutes": 60 if reached_limit else None,
    }


@router.post("/{chat_id}/{user_id}/mute")
async def mute_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    duration = data.duration_minutes
    muted_until = None if not duration else datetime.now(timezone.utc) + timedelta(minutes=duration)

    async with Bot(settings.BOT_TOKEN).context() as bot:
        try:
            target_member = await bot.get_chat_member(chat_id, user_id)
            if target_member.status in ("creator", "administrator"):
                raise HTTPException(403, "ادمین‌ها و صاحب گروه قابل سکوت نیستند")
            mention = build_member_mention(member, user_id, target_member.user)
        except HTTPException:
            raise
        except Exception:
            mention = build_member_mention(member, user_id)

        await bot.restrict_chat_member(
            chat_id,
            user_id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=muted_until,
        )

    member.status = "muted"
    member.muted_until = muted_until
    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="mute",
            reason=data.reason,
            details=(None if not duration else f"{duration} minutes"),
        )
    )
    await db.commit()
    return {
        "message": "عضو سکوت شد" if duration else "عضو به صورت دائمی سکوت شد",
        "duration_minutes": duration,
        "muted_until": muted_until,
    }


@router.post("/{chat_id}/{user_id}/unmute")
async def unmute_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    async with Bot(settings.BOT_TOKEN).context() as bot:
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

    member.status = "active"
    member.warn_count = 0
    member.muted_until = None
    member.warn_reset_at = None

    try:
        from bot.middlewares.enforce import clear_antiflood_member_state

        clear_antiflood_member_state(chat_id, user_id)
    except Exception:
        pass

    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="unmute",
            reason=data.reason,
        )
    )
    await db.commit()
    return {"message": "سکوت عضو رفع شد"}


@router.post("/{chat_id}/{user_id}/kick")
async def kick_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    async with Bot(settings.BOT_TOKEN).context() as bot:
        await bot.ban_chat_member(chat_id, user_id)
        await bot.unban_chat_member(chat_id, user_id)

    member.status = "kicked"
    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="kick",
            reason=data.reason,
        )
    )
    await db.commit()
    return {"message": "عضو از گروه اخراج شد"}


@router.post("/{chat_id}/{user_id}/ban")
async def ban_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    member.status = "banned"
    await db.commit()

    async with Bot(settings.BOT_TOKEN).context() as bot:
        await bot.ban_chat_member(chat_id, user_id)

    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="ban",
            reason=data.reason,
        )
    )
    await db.commit()
    return {"message": "عضو مسدود شد"}


@router.post("/{chat_id}/{user_id}/unban")
async def unban_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    member.status = "active"
    await db.commit()

    async with Bot(settings.BOT_TOKEN).context() as bot:
        await bot.unban_chat_member(chat_id, user_id)
    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="unban",
            reason=data.reason,
        )
    )
    await db.commit()
    return {"message": "مسدودی عضو رفع شد"}


@router.post("/{chat_id}/{user_id}/unwarn")
async def unwarn_member(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")
    if member.warn_count <= 0:
        return {"message": "عضو اخطاری ندارد", "warn_count": 0}

    member.warn_count -= 1
    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="unwarn",
            reason=data.reason or "برداشتن یک اخطار",
        )
    )
    await db.commit()
    return {"message": "یک اخطار برداشته شد", "warn_count": member.warn_count}


@router.post("/{chat_id}/{user_id}/clear-warns")
async def clear_member_warns(chat_id: int, user_id: int, data: MemberAction, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    member = await get_member(db, chat_id, user_id)
    if not member:
        raise HTTPException(404, "عضو در فهرست گروه پیدا نشد")

    member.warn_count = 0
    db.add(
        ModerationLog(
            group_chat_id=chat_id,
            user_telegram_id=user_id,
            admin_telegram_id=0,
            action="clear_warns",
            reason=data.reason or "پاک‌کردن همه اخطارها",
        )
    )
    await db.commit()
    return {"message": "همه اخطارهای عضو پاک شد", "warn_count": 0}


@router.get("/{chat_id}/leaderboard")
async def leaderboard(chat_id: int, limit: int = 10, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    result = await db.execute(
        select(GroupMember)
        .where(
            GroupMember.group_chat_id == chat_id,
            GroupMember.status.notin_(["left", "kicked", "banned"]),
        )
        .order_by(GroupMember.points.desc(), GroupMember.message_count.desc())
        .limit(max(1, min(limit, 100)))
    )
    members = list(result.scalars().all())

    settings_result = await db.execute(
        select(GroupSettings).join(Group, GroupSettings.group_id == Group.id).where(Group.chat_id == chat_id)
    )
    group_settings = settings_result.scalar_one_or_none()

    rows = []
    for rank, member in enumerate(members, start=1):
        if is_deleted_name(member.first_name):
            continue
        points = member.points or 0
        message_count = (member.historical_message_count or 0) + (member.message_count or 0)
        level, _, _, _, _ = calculate_level(
            message_count,
            points,
            getattr(group_settings, "level_names", None),
            getattr(group_settings, "level_thresholds", None),
            getattr(group_settings, "level_max_score", None),
            getattr(group_settings, "level_points_cap", None),
            getattr(group_settings, "level_messages_cap", None),
            getattr(group_settings, "level_points_weight", None),
        )
        full_name = (
            " ".join(part for part in (member.first_name, member.last_name) if part)
            or member.username
            or "کاربر"
        )
        rows.append(
            {
                "rank": rank,
                "telegram_id": member.user_telegram_id,
                "name": full_name,
                "points": points,
                "daily_points": member.daily_points or 0,
                "message_count": message_count,
                "level": level,
            }
        )
    return rows