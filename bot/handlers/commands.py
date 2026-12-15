from aiogram.filters import Filter
from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember
from shared.levels import calculate_level, parse_level_settings
from bot.services.template import persian_datetime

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
    template = (settings.personal_stats_template if settings else None) or (
        "📊 آمار شما\n"
        "💯 پیام‌ها: {message_count}\n"
        "🏅 امتیازها: {points}\n"
        "🏆 سطح: {level}\n"
        "📈 تا {next_level}: {progress}   {progress_bar}%"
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
    )

    if "{progress" not in template and "{progress_bar}" not in template:
        text += f"\n📈 تا {next_level}: {progress_percent}%\n{progress_bar}"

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