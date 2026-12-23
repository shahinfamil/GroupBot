import json
import re
from datetime import datetime

from aiogram.filters import Filter
from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember
from shared.levels import calculate_level, parse_level_settings
from bot.services.template import IRAN_TIMEZONE, persian_datetime

router = Router()

DELETED_NAMES = {
    "deleted account",
    "deletedaccount",
    "deleted user",
    "حساب حذف‌شده",
    "حساب حذف شده",
}


def is_deleted_member(member: GroupMember) -> bool:
    return str(member.first_name or "").strip().lower() in DELETED_NAMES


class IsStatsCommand(Filter):
    def __init__(self, commands: set[str]):
        self.commands = commands

    async def __call__(self, message: Message) -> bool:
        if not message.text:
            return False
        return normalize(message.text) in self.commands


def normalize(text: str) -> str:
    text = (text or "").strip().lower()
    if text.startswith("/"):
        text = text[1:].strip()
    if "@" in text:
        text = text.split("@", 1)[0].strip()
    return text.replace("‌", " ").strip()


async def get_group_settings(chat_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group).options(selectinload(Group.settings)).where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
        return group.settings if group else None


PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def persian_number(value: int) -> str:
    text = f"{value:,}".replace(",", "٬")
    return text.translate(PERSIAN_DIGITS)


def format_membership_duration(joined_at: datetime) -> str:
    if joined_at.tzinfo is None:
        joined_at = joined_at.replace(tzinfo=IRAN_TIMEZONE)
    else:
        joined_at = joined_at.astimezone(IRAN_TIMEZONE)
    now = datetime.now(IRAN_TIMEZONE)
    elapsed_seconds = max(int((now - joined_at).total_seconds()), 0)
    days, remaining_seconds = divmod(elapsed_seconds, 24 * 60 * 60)
    hours, remaining_seconds = divmod(remaining_seconds, 60 * 60)
    minutes = remaining_seconds // 60

    if days:
        parts = [f"{persian_number(days)} روز"]
        if hours:
            parts.append(f"{persian_number(hours)} ساعت")
        return " و ".join(parts)
    if hours:
        parts = [f"{persian_number(hours)} ساعت"]
        if minutes:
            parts.append(f"{persian_number(minutes)} دقیقه")
        return " و ".join(parts)
    if minutes:
        return f"{persian_number(minutes)} دقیقه"
    return "کمتر از یک دقیقه"


MAX_POINTS_BALANCE = 2_147_483_647


def parse_manual_points_change(text: str | None) -> int | None:
    if not text:
        return None

    normalized = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    if not re.fullmatch(r"[+-]\d+", normalized):
        return None
    if len(normalized) > 11:
        return None

    amount = int(normalized)
    if amount == 0 or abs(amount) > MAX_POINTS_BALANCE:
        return None
    return amount


class IsManualPointsAdjustment(Filter):
    async def __call__(self, message: Message) -> bool:
        return bool(message.reply_to_message and parse_manual_points_change(message.text))


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsManualPointsAdjustment(),
)
async def adjust_member_points(message: Message, bot):
    if not message.from_user or not message.reply_to_message or not message.reply_to_message.from_user:
        return

    target = message.reply_to_message.from_user
    if target.is_bot:
        await message.reply("امتیازدهی به ربات‌ها امکان‌پذیر نیست.", parse_mode=None)
        return

    try:
        admin = await bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        await message.reply("امکان بررسی دسترسی شما وجود ندارد؛ دوباره تلاش کنید.", parse_mode=None)
        return

    if admin.status not in ("creator", "administrator"):
        await message.reply("فقط ادمین‌ها می‌توانند امتیاز اعضا را تغییر دهند.", parse_mode=None)
        return

    group_settings = await get_group_settings(message.chat.id)
    try:
        allowed_admin_ids = {
            int(user_id)
            for user_id in json.loads(getattr(group_settings, "manual_points_admin_ids", "[]") or "[]")
            if int(user_id) > 0
        }
    except (TypeError, ValueError, json.JSONDecodeError):
        allowed_admin_ids = set()
    if allowed_admin_ids and message.from_user.id not in allowed_admin_ids:
        await message.reply("شما اجازه امتیازدهی دستی در این گروه را ندارید.", parse_mode=None)
        return

    amount = parse_manual_points_change(message.text)
    if amount is None:
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.user_telegram_id == target.id,
            )
        )
        member = result.scalar_one_or_none()
        if member is None:
            member = GroupMember(
                group_chat_id=message.chat.id,
                user_telegram_id=target.id,
                username=target.username,
                first_name=target.first_name,
                last_name=target.last_name,
                role="member",
                status="active",
                points=0,
            )
            session.add(member)

        current_points = int(member.points or 0)
        new_points = max(0, current_points + amount)
        if new_points > MAX_POINTS_BALANCE:
            await message.reply("امتیاز عضو از حداکثر مقدار مجاز بیشتر می‌شود.", parse_mode=None)
            return

        member.points = new_points
        await session.commit()
        group_result = await session.execute(
            select(Group).options(selectinload(Group.settings)).where(Group.chat_id == message.chat.id)
        )
        group = group_result.scalar_one_or_none()
        group_settings = group.settings if group else None

    changed_amount = abs(new_points - current_points)
    if changed_amount == 0:
        action = "بدون تغییر"
    elif amount > 0:
        action = "اضافه شد"
    else:
        action = "کم شد"

    template = getattr(group_settings, "manual_points_message", None) or (
        "✅ {amount} امتیاز {action} برای {name}.\nامتیاز فعلی: {points}"
    )
    target_mention = target.mention_html()
    try:
        response = template.format(
            name=target_mention,
            amount=persian_number(changed_amount),
            points=persian_number(new_points),
            action=action,
        )
    except (KeyError, ValueError):
        response = (
            f"✅ {persian_number(changed_amount)} امتیاز {action} برای {target_mention}.\n"
            f"امتیاز فعلی: {persian_number(new_points)}"
        )
    await message.reply(response, parse_mode="HTML")


def build_leaderboard_template(template: str | None, default_title: str, rows: list[str]) -> str:
    title = default_title
    if template:
        try:
            rendered = template.format(leaderboard="\n".join(rows))
            if "{leaderboard}" not in template:
                rendered = f"{rendered}\n\n" + "\n".join(rows)
            return "\u200f" + rendered
        except (KeyError, ValueError):
            pass
    return "\u200f" + title + "\n" + "━" * 18 + "\n\n" + "\n".join(rows)


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsStatsCommand({"آمار من", "آمار خودم", "امار من", "امارخودم"}),
)
async def personal_stats_command(message: Message, bot):
    if not message.from_user:
        return

    settings = await get_group_settings(message.chat.id)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.user_telegram_id == message.from_user.id,
            )
        )
        member = result.scalar_one_or_none()

    member_is_outside = member is not None and member.status in ("left", "kicked", "banned")
    points = 0 if member_is_outside or member is None else (member.points or 0)
    message_count = (
        0
        if member_is_outside or member is None
        else ((member.historical_message_count or 0) + (member.message_count or 0))
    )

    level, combined_score, level_index, progress_percent, next_threshold = calculate_level(
        message_count,
        points,
        getattr(settings, "level_names", None),
        getattr(settings, "level_thresholds", None),
        getattr(settings, "level_max_score", None),
        getattr(settings, "level_points_cap", None),
        getattr(settings, "level_messages_cap", None),
        getattr(settings, "level_points_weight", None),
    )

    names, thresholds = parse_level_settings(
        getattr(settings, "level_names", None),
        getattr(settings, "level_thresholds", None),
    )
    next_level = names[level_index + 1] if level_index < len(names) - 1 else "آخرین سطح"
    progress_bar = "▓" * (progress_percent // 10) + "░" * (10 - (progress_percent // 10))

    name = (
        " ".join(part for part in (message.from_user.first_name, message.from_user.last_name) if part)
        or message.from_user.username
        or "کاربر"
    )
    joined_at = (
        getattr(member, "joined_at", None)
        if member and getattr(member, "join_date_verified", False)
        else None
    )
    join_date = persian_datetime(joined_at)[0] if joined_at else "نامشخص"
    membership_duration = format_membership_duration(joined_at) if joined_at else "نامشخص"
    template = (settings.personal_stats_template if settings else None) or ""
    legacy_default_templates = {
        "📊 آمار شما\n💬 پیام‌ها: {message_count}\n🏅 امتیازها: {points}\n🏆 سطح: {level}",
        "📊 آمار شما\n💬 پیام‌ها: {message_count}\n🏅 امتیازها: {points}\n🏆 سطح: {level}\n📈 تا {next_level}: {progress}   {progress_bar}%",
    }
    if not template or template in legacy_default_templates:
        template = (
            "📊 آمار {name}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💬 پیام‌ها: {message_count}\n"
            "🏅 امتیازها: {points}\n"
            "🏆 سطح فعلی: {level}\n"
            "📈 پیشرفت تا {next_level}: {progress}% {progress_bar}\n"
            "📅 تاریخ عضویت: {join_date}\n"
            "⏳ مدت عضویت: {membership_duration}"
        )
    text = template.format(
        name=name,
        message_count=message_count,
        points=points,
        level=level,
        progress=progress_percent,
        progress_bar=progress_bar,
        next_level=next_level,
        combined_score=combined_score,
        join_date=join_date,
        membership_duration=membership_duration,
    )

    if "{progress" not in template and "{progress_bar}" not in template:
        text += f"\n📈 پیشرفت تا {next_level}: {progress_percent}% {progress_bar}"
    if "{join_date}" not in template:
        text += f"\n📅 تاریخ عضویت: {join_date}"
    if "{membership_duration}" not in template:
        text += f"\n⏳ مدت عضویت: {membership_duration}"

    await message.reply(text, parse_mode=None)


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsStatsCommand(
        {
            "آمار امتیازات",
            "آمار امتیازها",
            "امارامتیازات",
            "امارامتیازها",
            "آمارامتیازات",
            "آمارامتیازها",
        }
    ),
)
async def points_stats_command(message: Message, bot):
    if not message.from_user:
        return

    try:
        sender = await bot.get_chat_member(message.chat.id, message.from_user.id)
        if sender.status not in ("creator", "administrator"):
            await message.reply("فقط ادمین‌ها می‌توانند آمار را ببینند.")
            return
    except Exception:
        return

    settings = await get_group_settings(message.chat.id)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember)
            .where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.status.notin_(["left", "kicked", "banned"]),
            )
            .order_by(GroupMember.points.desc(), GroupMember.message_count.desc())
            .limit(20)
        )
        members = list(result.scalars().all())

    if not members:
        await message.reply("هنوز امتیازی ثبت نشده است.", parse_mode=None)
        return

    medals = ("🥇", "🥈", "🥉")
    rows = []
    rank = 0
    for member in members:
        if is_deleted_member(member):
            continue
        rank += 1
        if rank > 10:
            break
        name = (
            " ".join(part for part in (member.first_name, member.last_name) if part)
            or member.username
            or "کاربر"
        )
        medal = medals[rank - 1] if rank <= 3 else "🔹"
        rows.append(
            f"{medal}\u200fنفر {persian_number(rank)} -  {name}  با  {persian_number(member.points or 0)} امتیاز"
        )

    if not rows:
        await message.reply("هنوز امتیازی ثبت نشده است.", parse_mode=None)
        return

    template = getattr(settings, "points_leaderboard_template", None)
    text = build_leaderboard_template(template, "🏆 رتبه‌بندی امتیازات", rows)
    await message.reply(text, parse_mode=None)


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsStatsCommand({"آمار گروه", "امار گروه", "آمارگروه", "امارگروه"}),
)
async def group_stats_command(message: Message, bot):
    if not message.from_user:
        return

    try:
        sender = await bot.get_chat_member(message.chat.id, message.from_user.id)
        if sender.status not in ("creator", "administrator"):
            await message.reply("فقط ادمین‌ها می‌توانند آمار را ببینند.")
            return
    except Exception:
        return

    async with AsyncSessionLocal() as session:
        total_expr = func.coalesce(GroupMember.historical_message_count, 0) + func.coalesce(
            GroupMember.message_count, 0
        )
        total_result = await session.execute(
            select(func.coalesce(func.sum(total_expr), 0)).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.status.notin_(["left", "kicked", "banned"]),
            )
        )
        total_messages = int(total_result.scalar_one() or 0)

        result = await session.execute(
            select(GroupMember)
            .where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.status.notin_(["left", "kicked", "banned"]),
            )
            .order_by(total_expr.desc(), GroupMember.points.desc())
            .limit(80)
        )
        members = list(result.scalars().all())

    if not members:
        await message.reply("هنوز آماری برای پیام‌های گروه ثبت نشده است.", parse_mode=None)
        return

    persian_date, persian_time = persian_datetime()
    lines = [
        "◄ آمار کلی فعالیت ها تا این لحظه",
        "",
        f"• {persian_date}",
        f"• ساعت : {persian_time}",
        f"• کل پیام ها : {persian_number(total_messages)}",
        "",
    ]

    rank = 0
    for member in members:
        if is_deleted_member(member):
            continue
        combined = (member.historical_message_count or 0) + (member.message_count or 0)
        if combined <= 0:
            continue
        rank += 1
        name = (
            " ".join(part for part in (member.first_name, member.last_name) if part)
            or member.username
            or f"کاربر {member.user_telegram_id}"
        )
        lines.append(f"نفر {persian_number(rank)} - {name} با {persian_number(combined)} پیام")

    text = "\u200f" + "\n".join(lines)
    await message.reply(text, parse_mode=None)
    
    
# ---------- کردیت تحقیق ----------
class IsResearchCreditCommand(Filter):
    async def __call__(self, message: Message) -> bool:
        if not message.text or not message.from_user:
            return False
        if message.chat.type not in ("group", "supergroup"):
            return False
        n = normalize(message.text)
        if n in {"کردیت", "کردیت تحقیق", "credit", "research credit"}:
            return True
        if n.startswith("تبدیل کردیت"):
            return True
        if n.startswith("convert credit"):
            return True
        return False

@router.message(IsResearchCreditCommand())
async def research_credit_handler(message: Message):
    if not message.from_user:
        return

    from bot.services.research_credits import (
        convert_points_to_credits,
        format_balance_message,
        get_balance,
        load_group_settings,
    )

    settings = await load_group_settings(message.chat.id)
    if settings is None:
        return
    if not bool(getattr(settings, "research_credits_enabled", True)):
        await message.reply("سیستم کردیت تحقیق در این گروه خاموش است.")
        return

    text = normalize(message.text or "")

    if text in {"کردیت", "کردیت تحقیق", "credit", "research credit"}:
        bal = await get_balance(message.chat.id, message.from_user.id, settings)
        await message.reply(format_balance_message(bal, settings))
        return

    count = 1
    raw = (message.text or "").translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    )
    m = re.search(r"(\d+)", raw)
    if m:
        count = max(1, min(100, int(m.group(1))))

    ok, msg, _bal = await convert_points_to_credits(
        message.chat.id,
        message.from_user.id,
        credit_count=count,
        settings=settings,
    )
    await message.reply(msg)