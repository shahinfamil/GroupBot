"""کردیت رایگان روزانه + کردیت خریداری‌شده برای You Research."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember
from bot.services.template import to_persian_digits
logger = logging.getLogger(__name__)
TEHRAN = ZoneInfo("Asia/Tehran")


def today_tehran() -> date:
    return datetime.now(TEHRAN).date()

def _p(value) -> str:
    """عدد لاتین → فارسی تا در RTL به‌هم نریزد."""
    return to_persian_digits(value)

@dataclass
class ResearchBalance:
    free_daily: int
    free_used: int
    free_left: int
    credits: int
    enabled: bool
    points_per_credit: int

    @property
    def total_available(self) -> int:
        return self.free_left + max(0, self.credits)


async def load_group_settings(chat_id: int):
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


async def get_free_used(chat_id: int, user_id: int, day: date | None = None) -> int:
    day = day or today_tehran()
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT free_used FROM research_usage "
                "WHERE group_chat_id = :gid AND user_telegram_id = :uid "
                "AND usage_date = :d"
            ),
            {"gid": chat_id, "uid": user_id, "d": day},
        )
        row = result.first()
        return int(row[0]) if row else 0


async def get_balance(chat_id: int, user_id: int, settings=None) -> ResearchBalance:
    if settings is None:
        settings = await load_group_settings(chat_id)

    enabled = True
    free_daily = 5
    points_per = 10
    if settings is not None:
        enabled = bool(getattr(settings, "research_credits_enabled", True))
        free_daily = max(0, int(getattr(settings, "research_daily_free", 5) or 0))
        points_per = max(1, int(getattr(settings, "research_points_per_credit", 10) or 10))

    free_used = await get_free_used(chat_id, user_id)
    free_left = max(0, free_daily - free_used)

    credits = 0
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == chat_id,
                GroupMember.user_telegram_id == user_id,
            )
        )
        member = result.scalar_one_or_none()
        if member is not None:
            credits = max(0, int(getattr(member, "research_credits", 0) or 0))

    return ResearchBalance(
        free_daily=free_daily,
        free_used=free_used,
        free_left=free_left,
        credits=credits,
        enabled=enabled,
        points_per_credit=points_per,
    )


async def try_consume_research(chat_id: int, user_id: int, settings=None) -> tuple[bool, ResearchBalance]:
    if settings is None:
        settings = await load_group_settings(chat_id)

    bal = await get_balance(chat_id, user_id, settings)
    if not bal.enabled:
        return True, bal

    day = today_tehran()
    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO research_usage (group_chat_id, user_telegram_id, usage_date, free_used)
                VALUES (:gid, :uid, :d, 0)
                ON CONFLICT (group_chat_id, user_telegram_id, usage_date) DO NOTHING
                """
            ),
            {"gid": chat_id, "uid": user_id, "d": day},
        )
        result = await session.execute(
            text(
                "SELECT free_used FROM research_usage "
                "WHERE group_chat_id = :gid AND user_telegram_id = :uid "
                "AND usage_date = :d FOR UPDATE"
            ),
            {"gid": chat_id, "uid": user_id, "d": day},
        )
        row = result.first()
        free_used = int(row[0]) if row else 0
        free_daily = bal.free_daily

        if free_used < free_daily:
            await session.execute(
                text(
                    "UPDATE research_usage SET free_used = free_used + 1 "
                    "WHERE group_chat_id = :gid AND user_telegram_id = :uid "
                    "AND usage_date = :d"
                ),
                {"gid": chat_id, "uid": user_id, "d": day},
            )
            await session.commit()
            bal.free_used = free_used + 1
            bal.free_left = max(0, free_daily - bal.free_used)
            return True, bal

        result = await session.execute(
            select(GroupMember)
            .where(
                GroupMember.group_chat_id == chat_id,
                GroupMember.user_telegram_id == user_id,
            )
            .with_for_update()
        )
        member = result.scalar_one_or_none()
        if member is None:
            await session.commit()
            return False, bal

        credits = max(0, int(getattr(member, "research_credits", 0) or 0))
        if credits <= 0:
            await session.commit()
            return False, bal

        member.research_credits = credits - 1
        await session.commit()
        bal.credits = credits - 1
        bal.free_left = 0
        return True, bal


async def convert_points_to_credits(
    chat_id: int,
    user_id: int,
    credit_count: int = 1,
    settings=None,
) -> tuple[bool, str, ResearchBalance | None]:
    credit_count = max(1, int(credit_count or 1))
    if settings is None:
        settings = await load_group_settings(chat_id)
    if settings is None:
        return False, "تنظیمات گروه پیدا نشد.", None

    if not bool(getattr(settings, "research_credits_enabled", True)):
        return False, "سیستم کردیت تحقیق در این گروه خاموش است.", None

    points_per = max(1, int(getattr(settings, "research_points_per_credit", 10) or 10))
    cost = points_per * credit_count

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember)
            .where(
                GroupMember.group_chat_id == chat_id,
                GroupMember.user_telegram_id == user_id,
            )
            .with_for_update()
        )
        member = result.scalar_one_or_none()
        if member is None:
            return False, "اول باید عضو گروه باشی و پیام بفرستی.", None

        points = max(0, int(member.points or 0))
        if points < cost:
            return (
                False,
                f"امتیاز کافی نیست. برای {_p(credit_count)} کردیت به {_p(cost)} امتیاز نیاز داری (الان {_p(points)}).",
                None,
            )

        member.points = points - cost
        member.research_credits = max(0, int(getattr(member, "research_credits", 0) or 0)) + credit_count
        await session.commit()

        total_credits = int(member.research_credits)
        points_left = int(member.points)

    bal = await get_balance(chat_id, user_id, settings)
    tmpl = getattr(settings, "research_convert_message", None) or (
        "✅ {credits} کردیت تحقیق اضافه شد.\n"
        "امتیاز کم‌شده: {points_spent}\n"
        "امتیاز باقی: {points}\n"
        "کردیت کل: {total_credits}"
    )
    msg = (
        tmpl.replace("{credits}", _p(credit_count))
        .replace("{points_spent}", _p(cost))
        .replace("{points}", _p(points_left))
        .replace("{total_credits}", _p(total_credits))
        .replace("{cost}", _p(cost))
    )
    return True, msg, bal


def format_no_credit_message(settings, bal: ResearchBalance) -> str:
    tmpl = getattr(settings, "research_no_credit_message", None) or (
        "کردیت تحقیق نداری.\n"
        "سهمیه رایگان روزانه: {free_left}/{free_daily}\n"
        "کردیت خریداری‌شده: {credits}\n"
        "برای تبدیل امتیاز: تبدیل کردیت"
    )
    return (
        tmpl.replace("{free_left}", _p(bal.free_left))
        .replace("{free_daily}", _p(bal.free_daily))
        .replace("{free_used}", _p(bal.free_used))
        .replace("{credits}", _p(bal.credits))
        .replace("{points_per_credit}", _p(bal.points_per_credit))
    )


def format_balance_message(bal: ResearchBalance, settings=None) -> str:
    tmpl = None
    if settings is not None:
        tmpl = getattr(settings, "research_balance_message", None)
    tmpl = tmpl or (
        "📊 وضعیت کردیت تحقیق\n"
        "🆓 رایگان امروز: {free_left}/{free_daily}\n"
        "💳 کردیت خریداری‌شده: {credits}\n"
        "✨ قابل استفاده: {total}\n"
        "💱 هر کردیت = {points_per_credit} امتیاز\n"
        "تبدیل: تبدیل کردیت یا تبدیل کردیت 3"
    )
    return (
        tmpl.replace("{free_left}", _p(bal.free_left))
        .replace("{free_daily}", _p(bal.free_daily))
        .replace("{free_used}", _p(bal.free_used))
        .replace("{credits}", _p(bal.credits))
        .replace("{total}", _p(bal.total_available))
        .replace("{total_available}", _p(bal.total_available))
        .replace("{points_per_credit}", _p(bal.points_per_credit))
    )