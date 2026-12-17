from datetime import datetime
from zoneinfo import ZoneInfo

try:
    import jdatetime
except ImportError:
    jdatetime = None

PERSIAN_WEEKDAY = ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
PERSIAN_MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
IRAN_TIMEZONE = ZoneInfo("Asia/Tehran")


def to_persian_digits(value) -> str:
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def persian_datetime(now: datetime | None = None):
    if now is None:
        now = datetime.now(IRAN_TIMEZONE)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IRAN_TIMEZONE)
    else:
        now = now.astimezone(IRAN_TIMEZONE)
    if jdatetime:
        jalali = jdatetime.datetime.fromgregorian(datetime=now)
        weekday = PERSIAN_WEEKDAY[jalali.weekday()]
        month = PERSIAN_MONTHS[jalali.month - 1]
        date = f"{weekday} {to_persian_digits(f'{jalali.day:02d}')} {month} {to_persian_digits(jalali.year)}"
    else:
        date = to_persian_digits(now.strftime("%Y-%m-%d"))
    time = to_persian_digits(now.strftime("%H:%M"))
    return date, time


def format_template(template: str, *, name: str = "", mention_name: str = "", username: str = "", user_id: int | None = None,
                    group_title: str = "", member_count: int | None = None, group_chat_id: int | None = None) -> str:
    persian_date, persian_time = persian_datetime()
    values = {
        "name": mention_name or name,
        "mention": mention_name or name,
        "mention_name": mention_name or name,
        "username": f"@{username}" if username else mention_name or name,
        "id": str(user_id or ""),
        "user_id": str(user_id or ""),
        "group_name": group_title,
        "group_title": group_title,
        "group": group_title,
        "chat_title": group_title,
        "chat_name": group_title,
        "title": group_title,
        "نام_گروه": group_title,
        "group_id": str(group_chat_id or ""),
        "chat_id": str(group_chat_id or ""),
        "date": persian_date,
        "persian_date": persian_date,
        "time": persian_time,
        "persian_time": persian_time,
        "datetime": f"📆 تاریخ عضویت : {persian_date}\n⏰ زمان عضویت : {persian_time}",
        "member_count": str(member_count or ""),
    }
    rendered = template or ""
    for key, value in values.items():
        rendered = rendered.replace("{" + key + "}", value)
    return rendered
