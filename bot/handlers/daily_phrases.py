import json
from datetime import datetime, timedelta, timezone

from aiogram import F, Router
from aiogram.filters import Filter
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember
from bot.handlers.custom_replies import apply_custom_reply
from bot.services.template import persian_datetime, to_persian_digits

router = Router()


def normalize_phrase(text: str | None) -> str:
    if not text:
        return ""
    normalized = " ".join(str(text).strip().lower().replace("‌", " ").split())
    return normalized.strip(" !?؟،,.-_:؛")


def parse_daily_phrases(raw: str | None) -> list[tuple[str, int]]:
    parsed: list[tuple[str, int]] = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        phrase, amount_text = line.rsplit("|", 1)
        phrase = normalize_phrase(phrase)
        try:
            amount = int(amount_text.strip())
        except (TypeError, ValueError):
            continue
        if phrase and amount > 0:
            parsed.append((phrase, amount))
    return list(dict.fromkeys(parsed))


def format_phrase_cooldown(now_dt: datetime, available_dt: datetime) -> str:
    remaining = max(timedelta(0), available_dt - now_dt)
    total_minutes = max(1, int((remaining.total_seconds() + 59) // 60))
    hours, minutes = divmod(total_minutes, 60)

    if hours:
        remaining_text = f"{to_persian_digits(hours)} ساعت"
        if minutes:
            remaining_text += f" و {to_persian_digits(minutes)} دقیقه"
    else:
        remaining_text = f"{to_persian_digits(minutes)} دقیقه"

    local_available = available_dt.astimezone()
    _, time_text = persian_datetime(local_available)
    return (
        f"❌امکان امتیاز دوباره نیست.\n"
        f"🕒 حدود {remaining_text} دیگر در ساعت {time_text} تلاش کنید."
    )


def get_phrases(settings) -> list[tuple[str, int]]:
    phrases = parse_daily_phrases(getattr(settings, "daily_points_phrases", None))
    if phrases:
        return phrases
    legacy_phrase = normalize_phrase(getattr(settings, "daily_points_phrase", None))
    legacy_amount = int(getattr(settings, "daily_points_amount", 10) or 10)
    if legacy_phrase:
        return [(legacy_phrase, legacy_amount)]
    return []


async def load_group_settings(chat_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
    return group.settings if group else None


class IsDailyPhrase(Filter):
    async def __call__(self, message: Message, group_settings=None) -> bool:
        if not message.text or not message.from_user:
            return False

        settings = group_settings
        if settings is None:
            settings = await load_group_settings(message.chat.id)
        if not settings:
            return False
        if not getattr(settings, "points_enabled", False):
            return False
        if not getattr(settings, "daily_points_enabled", False):
            return False

        phrases = get_phrases(settings)
        if not phrases:
            return False

        text = normalize_phrase(message.text)
        return any(text == phrase for phrase, _ in phrases)


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsDailyPhrase(),
)
async def daily_phrase_handler(message: Message, group_settings=None):
    if not message.from_user:
        return

    settings = group_settings
    if settings is None:
        settings = await load_group_settings(message.chat.id)
    if not settings:
        return

    phrases = get_phrases(settings)
    normalized_text = normalize_phrase(message.text or "")
    matched = next(((p, a) for p, a in phrases if p == normalized_text), None)
    if not matched:
        return

    phrase, amount = matched
    print(f"[DAILY] matched phrase={phrase!r} amount={amount}", flush=True)

    # A matched message is consumed by this handler, so the custom-reply
    # fallback router will not see it. Run custom replies here as well so a
    # phrase can award points and apply its configured reaction/reply.
    await apply_custom_reply(message, message.bot)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == message.chat.id,
                GroupMember.user_telegram_id == message.from_user.id,
            )
        )
        member = result.scalar_one_or_none()

        if member is None:
            member = GroupMember(
                group_chat_id=message.chat.id,
                user_telegram_id=message.from_user.id,
                username=message.from_user.username,
                first_name=message.from_user.first_name,
                last_name=message.from_user.last_name,
                role="member",
                status="active",
            )
            session.add(member)
            await session.flush()

        if member.status in ("left", "kicked", "banned"):
            return

        try:
            claims = json.loads(member.daily_phrase_claims or "{}")
            if not isinstance(claims, dict):
                claims = {}
        except (json.JSONDecodeError, TypeError):
            claims = {}

        now_dt = datetime.now(timezone.utc)
        reset_hours = max(1, int(getattr(settings, "daily_points_reset_hours", 24) or 24))
        last_claim = claims.get(phrase)
        eligible = True
        available_dt = now_dt

        if last_claim:
            try:
                last_dt = datetime.fromisoformat(str(last_claim).replace("Z", "+00:00"))
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                available_dt = last_dt + timedelta(hours=reset_hours)
                eligible = now_dt >= available_dt
            except (TypeError, ValueError):
                eligible = True

        if eligible:
            member.points = (member.points or 0) + amount
            member.daily_points = (member.daily_points or 0) + amount
            member.last_daily_claim = now_dt
            claims[phrase] = now_dt.isoformat()
            member.daily_phrase_claims = json.dumps(claims, ensure_ascii=False)
            await session.commit()

            template = getattr(settings, "daily_points_reward_message", None)
            reward_text = template or "🎯 شما {amount} امتیاز گرفتید! امتیاز کل: {points}"
            try:
                reply_text = reward_text.format(
                    amount=amount,
                    points=member.points,
                    phrase=phrase,
                )
            except (KeyError, ValueError):
                reply_text = (
                    reward_text
                    .replace("{amount}", str(amount))
                    .replace("{points}", str(member.points))
                    .replace("{phrase}", phrase)
                )
            await message.reply(reply_text)
        else:
            await message.reply(format_phrase_cooldown(now_dt, available_dt))