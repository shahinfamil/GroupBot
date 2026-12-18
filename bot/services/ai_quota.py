from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from backend.app.db.session import AsyncSessionLocal

TEHRAN = ZoneInfo("Asia/Tehran")


def today_tehran() -> date:
    return datetime.now(TEHRAN).date()


def reset_time_label() -> str:
    return "۰۰:۰۰ به‌وقت تهران"


async def get_used_count(user_id: int, day: date | None = None) -> int:
    day = day or today_tehran()
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT used_count FROM ai_usage "
                "WHERE user_telegram_id = :uid AND usage_date = :d"
            ),
            {"uid": user_id, "d": day},
        )
        row = result.first()
        return int(row[0]) if row else 0


async def try_consume(user_id: int, limit: int) -> tuple[bool, int]:
    """
    یک واحد مصرف می‌کند اگر زیر سقف باشد.
    خروجی: (مجاز؟, تعداد مصرف‌شده بعد از عمل)
    """
    day = today_tehran()
    limit = max(1, int(limit or 1))

    async with AsyncSessionLocal() as session:
        # upsert
        await session.execute(
            text(
                """
                INSERT INTO ai_usage (user_telegram_id, usage_date, used_count)
                VALUES (:uid, :d, 0)
                ON CONFLICT (user_telegram_id, usage_date) DO NOTHING
                """
            ),
            {"uid": user_id, "d": day},
        )
        result = await session.execute(
            text(
                "SELECT used_count FROM ai_usage "
                "WHERE user_telegram_id = :uid AND usage_date = :d FOR UPDATE"
            ),
            {"uid": user_id, "d": day},
        )
        row = result.first()
        used = int(row[0]) if row else 0
        if used >= limit:
            await session.commit()
            return False, used

        await session.execute(
            text(
                "UPDATE ai_usage SET used_count = used_count + 1 "
                "WHERE user_telegram_id = :uid AND usage_date = :d"
            ),
            {"uid": user_id, "d": day},
        )
        await session.commit()
        return True, used + 1