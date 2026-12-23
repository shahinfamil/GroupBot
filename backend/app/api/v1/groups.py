import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from aiogram import Bot
from aiogram.types import ChatPermissions
from sqlalchemy import select, desc
from backend.app.models.group import Group
from backend.app.models.userbot_extraction import UserBotExtractionJob
from backend.app.api.deps import require_admin
from backend.app.db.session import get_db
from backend.app.services.group_service import get_all_active_groups, get_group_by_chat_id
from backend.app.core.config import settings

router = APIRouter(prefix="/groups", tags=["Groups"])

DEFAULT_WELCOME_MESSAGE = "سلام {name} عزیز 👋\nبه گروه {group_name} خوش اومدی!\nتاریخ عضویت: {date} - ساعت: {time}"
DEFAULT_GOODBYE_MESSAGE = "{name} از گروه {group_name} خارج شد."


class GroupSettingsUpdate(BaseModel):
    welcome_enabled: Optional[bool] = None
    welcome_message: Optional[str] = None
    welcome_delete_after: Optional[int] = Field(default=None, ge=0, le=86400)
    goodbye_enabled: Optional[bool] = None
    goodbye_message: Optional[str] = None
    lock_ids: Optional[bool] = None
    antispam_enabled: Optional[bool] = None
    antiflood_enabled: Optional[bool] = None
    antiflood_limit: Optional[int] = Field(default=None, ge=2, le=100)
    antiflood_interval: Optional[int] = Field(default=None, ge=2, le=3600)
    lock_links: Optional[bool] = None
    lock_forwards: Optional[bool] = None
    lock_photos: Optional[bool] = None
    lock_videos: Optional[bool] = None
    lock_voices: Optional[bool] = None
    lock_music: Optional[bool] = None
    lock_stickers: Optional[bool] = None
    lock_gifs: Optional[bool] = None
    lock_documents: Optional[bool] = None
    lock_games: Optional[bool] = None
    lock_inline: Optional[bool] = None
    lock_reactions: Optional[bool] = None
    lock_polls: Optional[bool] = None
    lock_all: Optional[bool] = None
    warn_enabled: Optional[bool] = None
    warn_limit: Optional[int] = Field(default=None, ge=1, le=20)
    warn_action: Optional[Literal["mute", "kick", "ban"]] = None
    reply_commands_enabled: Optional[bool] = None
    reply_warn_command: Optional[str] = None
    reply_mute_command: Optional[str] = None
    reply_unmute_command: Optional[str] = None
    reply_kick_command: Optional[str] = None
    reply_ban_command: Optional[str] = None
    reply_unban_command: Optional[str] = None
    reply_ban_action: Optional[Literal["ban", "mute"]] = None
    reply_warn_message: Optional[str] = Field(default=None, max_length=4000)
    reply_mute_message: Optional[str] = Field(default=None, max_length=4000)
    antiflood_mute_message: Optional[str] = Field(default=None, max_length=4000)
    reply_unmute_message: Optional[str] = Field(default=None, max_length=4000)
    reply_kick_message: Optional[str] = Field(default=None, max_length=4000)
    reply_ban_message: Optional[str] = Field(default=None, max_length=4000)
    reply_unban_message: Optional[str] = Field(default=None, max_length=4000)
    reply_pardon_message: Optional[str] = Field(default=None, max_length=4000)
    force_subscribe_enabled: Optional[bool] = None
    force_subscribe_channel: Optional[str] = Field(default=None, max_length=100)
    rules_text: Optional[str] = Field(default=None, max_length=4000)
    points_enabled: Optional[bool] = None
    daily_points_enabled: Optional[bool] = None
    daily_points_phrase: Optional[str] = Field(default=None, max_length=200)
    daily_points_amount: Optional[int] = Field(default=None, ge=1, le=10000)
    daily_points_reset_hours: Optional[int] = Field(default=None, ge=1, le=168)
    daily_points_phrases: Optional[str] = Field(default=None, max_length=10000)
    daily_points_reward_message: Optional[str] = Field(default=None, max_length=4000)
    manual_points_message: Optional[str] = Field(default=None, max_length=4000)
    manual_points_admin_ids: Optional[list[int]] = Field(default=None, max_length=1000)
    personal_stats_template: Optional[str] = Field(default=None, max_length=4000)
    points_leaderboard_template: Optional[str] = Field(default=None, max_length=4000)
    group_leaderboard_template: Optional[str] = Field(default=None, max_length=4000)
    lock_locations: Optional[bool] = None
    level_names: Optional[str] = Field(default=None, max_length=400)
    level_thresholds: Optional[str] = Field(default=None, max_length=200)
    level_max_score: Optional[int] = Field(default=None, ge=1, le=100000)
    level_points_cap: Optional[int] = Field(default=None, ge=1, le=10000000)
    level_messages_cap: Optional[int] = Field(default=None, ge=1, le=10000000)
    level_points_weight: Optional[int] = Field(default=None, ge=1, le=99)
    custom_replies_enabled: Optional[bool] = None
    custom_replies_prefix_match: Optional[bool] = None
    custom_replies: Optional[str] = Field(default=None, max_length=10000)
    ai_enabled: Optional[bool] = None
    ai_group_enabled: Optional[bool] = None
    ai_only_reply: Optional[bool] = None
    ai_daily_limit: Optional[int] = Field(default=None, ge=1, le=500)
    ai_trigger_prefix: Optional[str] = Field(default=None, max_length=50)
    ai_system_prompt: Optional[str] = Field(default=None, max_length=4000)
    ai_quota_message: Optional[str] = Field(default=None, max_length=2000)
    ai_error_message: Optional[str] = Field(default=None, max_length=2000)
    ai_rate_limit_message: Optional[str] = Field(default=None, max_length=2000)
    research_credits_enabled: Optional[bool] = None
    research_daily_free: Optional[int] = Field(default=None, ge=0, le=100)
    research_points_per_credit: Optional[int] = Field(default=None, ge=1, le=100000)
    research_no_credit_message: Optional[str] = Field(default=None, max_length=2000)
    research_convert_message: Optional[str] = Field(default=None, max_length=2000)
    research_balance_message: Optional[str] = Field(default=None, max_length=2000)
    @field_validator(
        "welcome_delete_after",
        "warn_limit",
        mode="before",
    )
    @classmethod
    def validate_ranges(cls, v):
        if v is None:
            return v
        if not isinstance(v, int):
            raise ValueError("مقدار باید عدد صحیح باشد")
        return v

    @field_validator("warn_action", mode="before")
    @classmethod
    def validate_warn_action(cls, v):
        if v not in {"mute", "kick", "ban"}:
            raise ValueError("عملیات اخطار نامعتبر است")
        return v

    @field_validator("welcome_message", "goodbye_message", mode="before")
    @classmethod
    def validate_optional_text(cls, value):
        if value is not None and len(str(value)) > 4000:
            raise ValueError("متن نباید بیشتر از ۴۰۰۰ کاراکتر باشد")
        return value

    @field_validator("force_subscribe_channel")
    @classmethod
    def validate_channel(cls, value):
        if value:
            value = value.strip()
            if not (value.startswith("@") or "t.me/" in value):
                raise ValueError("کانال اجباری باید به‌شکل @نام_کانال یا لینک t.me باشد")
        return value

    @field_validator("manual_points_admin_ids")
    @classmethod
    def validate_manual_points_admin_ids(cls, value):
        if value is not None and (any(user_id <= 0 for user_id in value) or len(value) != len(set(value))):
            raise ValueError("فهرست ادمین‌های امتیازدهی نامعتبر است")
        return value


@router.get("/")
async def list_groups(db: AsyncSession = Depends(get_db), auth=Depends(require_admin)):
    groups = await get_all_active_groups(db)
    if auth.get("role") == "group_owner":
        allowed = {int(chat_id) for chat_id in auth.get("allowed_chat_ids", [])}
        groups = [group for group in groups if group.chat_id in allowed]
    return [
        {
            "id": g.id,
            "chat_id": g.chat_id,
            "title": g.title,
            "username": g.username,
            "is_active": g.is_active,
            "created_at": g.created_at,
        }
        for g in groups
    ]


@router.get("/{chat_id}")
async def get_group(chat_id: int, db: AsyncSession = Depends(get_db), _: str = Depends(require_admin)):
    group = await get_group_by_chat_id(db, chat_id)
    if not group:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد")

    s = group.settings
    return {
        "id": group.id,
        "chat_id": group.chat_id,
        "title": group.title,
        "username": group.username,
        "is_active": group.is_active,
        "settings": {
            "welcome_enabled": s.welcome_enabled,
            "welcome_message": s.welcome_message or DEFAULT_WELCOME_MESSAGE,
            "welcome_delete_after": s.welcome_delete_after,
            "goodbye_enabled": s.goodbye_enabled,
            "goodbye_message": s.goodbye_message or DEFAULT_GOODBYE_MESSAGE,
            "antispam_enabled": s.antispam_enabled,
            "antiflood_enabled": s.antiflood_enabled,
            "antiflood_limit": s.antiflood_limit,
            "antiflood_interval": s.antiflood_interval,
            "lock_ids": getattr(s, "lock_ids", False),
            "lock_links": s.lock_links,
            "lock_forwards": s.lock_forwards,
            "lock_photos": s.lock_photos,
            "lock_videos": s.lock_videos,
            "lock_voices": s.lock_voices,
            "lock_music": s.lock_music,
            "lock_stickers": s.lock_stickers,
            "lock_gifs": s.lock_gifs,
            "lock_documents": s.lock_documents,
            "lock_games": s.lock_games,
            "lock_inline": s.lock_inline,
            "lock_reactions": s.lock_reactions,
            "lock_polls": s.lock_polls,
            "lock_locations": s.lock_locations,
            "lock_all": s.lock_all,
            "warn_enabled": s.warn_enabled,
            "warn_limit": s.warn_limit,
            "warn_action": s.warn_action,
            "reply_commands_enabled": s.reply_commands_enabled,
            "reply_warn_command": s.reply_warn_command,
            "reply_mute_command": s.reply_mute_command,
            "reply_unmute_command": s.reply_unmute_command,
            "reply_kick_command": s.reply_kick_command,
            "reply_ban_command": s.reply_ban_command,
            "reply_unban_command": s.reply_unban_command,
            "reply_ban_action": s.reply_ban_action,
            "reply_warn_message": s.reply_warn_message,
            "reply_mute_message": s.reply_mute_message,
            "antiflood_mute_message": s.antiflood_mute_message,
            "reply_unmute_message": s.reply_unmute_message,
            "reply_kick_message": s.reply_kick_message,
            "reply_ban_message": s.reply_ban_message,
            "reply_unban_message": s.reply_unban_message,
            "reply_pardon_message": s.reply_pardon_message,
            "force_subscribe_enabled": s.force_subscribe_enabled,
            "force_subscribe_channel": s.force_subscribe_channel,
            "rules_text": s.rules_text,
            "points_enabled": s.points_enabled,
            "daily_points_enabled": s.daily_points_enabled,
            "daily_points_phrase": s.daily_points_phrase,
            "daily_points_amount": s.daily_points_amount,
            "daily_points_reset_hours": s.daily_points_reset_hours,
            "daily_points_phrases": s.daily_points_phrases,
            "daily_points_reward_message": s.daily_points_reward_message,
            "manual_points_message": s.manual_points_message,
            "manual_points_admin_ids": _parse_manual_points_admin_ids(s.manual_points_admin_ids),
            "personal_stats_template": s.personal_stats_template,
            "points_leaderboard_template": s.points_leaderboard_template,
            "group_leaderboard_template": s.group_leaderboard_template,
            "level_names": s.level_names,
            "level_thresholds": s.level_thresholds,
            "level_max_score": s.level_max_score,
            "level_points_cap": s.level_points_cap,
            "level_messages_cap": s.level_messages_cap,
            "level_points_weight": s.level_points_weight,
            "custom_replies_enabled": s.custom_replies_enabled,
            "custom_replies_prefix_match": s.custom_replies_prefix_match,
            "custom_replies": s.custom_replies or "[]",
            "ai_enabled": getattr(s, "ai_enabled", False),
            "ai_group_enabled": getattr(s, "ai_group_enabled", False),
            "ai_only_reply": getattr(s, "ai_only_reply", True),
            "ai_daily_limit": getattr(s, "ai_daily_limit", 20),
            "ai_trigger_prefix": getattr(s, "ai_trigger_prefix", None) or "هوشمند",
            "ai_system_prompt": getattr(s, "ai_system_prompt", None) or "",
            "ai_quota_message": getattr(s, "ai_quota_message", None) or "",
            "ai_error_message": getattr(s, "ai_error_message", None) or "",
            "ai_rate_limit_message": getattr(s, "ai_rate_limit_message", None) or "",
            "research_credits_enabled": getattr(s, "research_credits_enabled", True),
            "research_daily_free": getattr(s, "research_daily_free", 5),
            "research_points_per_credit": getattr(s, "research_points_per_credit", 10),
            "research_no_credit_message": getattr(s, "research_no_credit_message", None) or "",
            "research_convert_message": getattr(s, "research_convert_message", None) or "",
            "research_balance_message": getattr(s, "research_balance_message", None) or "",
        } if s else None
        
    }


def _parse_manual_points_admin_ids(value: str | None) -> list[int]:
    try:
        parsed = json.loads(value or "[]")
        return [int(user_id) for user_id in parsed if int(user_id) > 0] if isinstance(parsed, list) else []
    except (TypeError, ValueError, json.JSONDecodeError):
        return []


@router.get("/{chat_id}/administrators")
async def list_group_administrators(chat_id: int, _: str = Depends(require_admin)):
    try:
        async with Bot(settings.BOT_TOKEN).context() as bot:
            administrators = await bot.get_chat_administrators(chat_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="دریافت فهرست ادمین‌های گروه از تلگرام ممکن نشد") from exc

    return [
        {
            "telegram_id": administrator.user.id,
            "first_name": administrator.user.first_name,
            "last_name": administrator.user.last_name,
            "username": administrator.user.username,
            "is_creator": administrator.status == "creator",
        }
        for administrator in administrators
        if not administrator.user.is_bot
    ]


@router.patch("/{chat_id}/settings")
async def update_group_settings(
    chat_id: int,
    data: GroupSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_admin),
):
    group = await get_group_by_chat_id(db, chat_id)
    if not group or not group.settings:
        raise HTTPException(status_code=404, detail="گروه یا تنظیمات پیدا نشد")

    update_data = data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        if key == "manual_points_admin_ids":
            value = json.dumps(value, ensure_ascii=False)
        setattr(group.settings, key, value)

    await db.commit()
    await db.refresh(group.settings)

    if "lock_all" in update_data:
        unlocked = not bool(update_data["lock_all"])
        permissions = ChatPermissions(
            can_send_messages=unlocked,
            can_send_audios=unlocked,
            can_send_documents=unlocked,
            can_send_photos=unlocked,
            can_send_videos=unlocked,
            can_send_video_notes=unlocked,
            can_send_voice_notes=unlocked,
            can_send_polls=unlocked,
            can_send_other_messages=unlocked,
            can_add_web_page_previews=unlocked,
        )
        async with Bot(settings.BOT_TOKEN).context() as bot:
            await bot.set_chat_permissions(chat_id, permissions=permissions)

    if "lock_reactions" in update_data:
        can_react = not bool(update_data["lock_reactions"])
        async with Bot(settings.BOT_TOKEN).context() as bot:
            chat = await bot.get_chat(chat_id)
            current = chat.permissions
            if current is None:
                raise HTTPException(status_code=400, detail="مجوزهای فعلی گروه قابل دریافت نیست")
            permissions = current.model_copy(
                update={"can_react_to_messages": can_react}
            )
            await bot.set_chat_permissions(chat_id, permissions=permissions)

    return {"message": "تنظیمات با موفقیت آپدیت شد", "updated_fields": list(update_data.keys())}


def _job_to_status(job: UserBotExtractionJob | None, join_dates_imported: bool = False) -> dict:
    if job is None:
        return {
            "status": "completed" if join_dates_imported else "idle",
            "progress": 100 if join_dates_imported else 0,
            "scanned": 0,
            "total": 0,
            "updated_members": 0,
            "unresolved_members": 0,
            "error": None,
        }

    total = job.total or 0
    scanned = job.scanned or 0
    if job.status in ("completed",):
        progress = 100
    elif total > 0:
        progress = min(99, int(scanned * 100 / total))
    elif job.status == "running":
        progress = 5
    elif job.status == "queued":
        progress = 1
    else:
        progress = 0

    return {
        "status": job.status,
        "progress": progress,
        "scanned": scanned,
        "total": job.total,
        "updated_members": job.updated_members or 0,
        "unresolved_members": job.unresolved_members or 0,
        "error": job.error,
    }


@router.get("/{chat_id}/join-date-extraction")
async def get_join_date_extraction(
    chat_id: int,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_admin),
):
    group = await get_group_by_chat_id(db, chat_id)
    if not group:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد")

    result = await db.execute(
        select(UserBotExtractionJob)
        .where(
            UserBotExtractionJob.group_chat_id == chat_id,
            UserBotExtractionJob.job_type == "join_dates",
        )
        .order_by(desc(UserBotExtractionJob.id))
        .limit(1)
    )
    job = result.scalar_one_or_none()
    return _job_to_status(job, bool(getattr(group, "join_dates_imported", False)))


@router.post("/{chat_id}/join-date-extraction")
async def start_join_date_extraction(
    chat_id: int,
    force: bool = False,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_admin),
):
    group = await get_group_by_chat_id(db, chat_id)
    if not group:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد")

    # اگر جاب در حال اجراست، همان را برگردان
    result = await db.execute(
        select(UserBotExtractionJob)
        .where(
            UserBotExtractionJob.group_chat_id == chat_id,
            UserBotExtractionJob.job_type == "join_dates",
            UserBotExtractionJob.status.in_(("queued", "running")),
        )
        .order_by(desc(UserBotExtractionJob.id))
        .limit(1)
    )
    active = result.scalar_one_or_none()
    if active:
        return _job_to_status(active, bool(getattr(group, "join_dates_imported", False)))

    if force:
        group.join_dates_imported = False

    # اگر قبلاً کامل شده و force نیست
    if getattr(group, "join_dates_imported", False) and not force:
        return {
            "status": "completed",
            "progress": 100,
            "scanned": 0,
            "total": 0,
            "updated_members": 0,
            "unresolved_members": 0,
            "error": None,
        }

    job = UserBotExtractionJob(
        group_chat_id=chat_id,
        job_type="join_dates",
        status="queued",
        scanned=0,
        total=None,
        updated_members=0,
        unresolved_members=0,
        error=None,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return _job_to_status(job, False)