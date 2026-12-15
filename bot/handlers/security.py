from aiogram import Bot, F, Router
from aiogram.filters import Filter
from aiogram.types import ChatPermissions, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group

router = Router()


async def get_settings(chat_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group).options(selectinload(Group.settings)).where(Group.chat_id == chat_id)
        )
        group = result.scalar_one_or_none()
        return group.settings if group else None


def normalize(text: str) -> str:
    text = (text or "").strip().lower()
    if text.startswith("/"):
        text = text[1:].strip()
    if "@" in text:
        text = text.split("@", 1)[0].strip()
    return text.replace("‌", " ").strip()


LOCKS = {
    "lock_links": ("لینک", "لینک ها", "لینک‌ها", "link", "links"),
    "lock_forwards": ("فوروارد", "فورواردها", "forward", "forwards"),
    "lock_photos": ("عکس", "عکس ها", "عکس‌ها", "photo", "photos"),
    "lock_videos": ("ویدیو", "ویدیوها", "فیلم", "video", "videos"),
    "lock_voices": ("ویس", "ویس ها", "ویس‌ها", "صوتی", "voice", "voices"),
    "lock_stickers": ("استیکر", "استیکرها", "sticker", "stickers"),
    "lock_gifs": ("گیف", "گیفها", "گیف ها", "gif", "gifs"),
    "lock_documents": ("فایل", "فایلها", "سند", "document", "documents", "file"),
    "lock_games": ("بازی", "بازیها", "game", "games"),
    "lock_inline": ("اینلاین", "این لاین", "inline"),
    "lock_reactions": ("ری اکشن", "ری‌اکشن", "واکنش", "reaction", "reactions"),
    "lock_polls": ("نظر سنجی", "نظر‌سنجی", "نظرسنجی", "poll", "polls"),
    "lock_locations": ("لوکیشن", "موقعیت مکانی", "مکان", "location", "locations"),
    "lock_all": ("گروه", "کل گروه", "همه", "group", "all"),
}


def parse_lock(text: str):
    value = normalize(text)

    for close in ("قفل ", "بستن ", "lock ", "close ", "disable "):
        if value.startswith(close):
            target = normalize(value[len(close) :])
            unlock = False
            break
    else:
        unlock = True
        target = None
        for open_prefix in ("باز کردن ", "بازکردن ", "باز ", "unlock ", "open ", "enable "):
            if value.startswith(open_prefix):
                target = normalize(value[len(open_prefix) :])
                break
        if target is None:
            return None, False

    for field, aliases in LOCKS.items():
        if target in {normalize(alias) for alias in aliases}:
            return field, unlock

    return None, False


class IsLockCommand(Filter):
    async def __call__(self, message: Message) -> bool:
        if not message.text:
            return False
        field, _ = parse_lock(message.text)
        return field is not None


def build_permissions_from_settings(settings, unlock_all: bool | None = None) -> ChatPermissions:
    """مجوز پیش‌فرض اعضا را از فلگ‌های قفل در DB بساز."""
    if unlock_all is True:
        return ChatPermissions(
            can_send_messages=True,
            can_send_audios=True,
            can_send_documents=True,
            can_send_photos=True,
            can_send_videos=True,
            can_send_video_notes=True,
            can_send_voice_notes=True,
            can_send_polls=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_react_to_messages=True,
        )
    if unlock_all is False or getattr(settings, "lock_all", False):
        return ChatPermissions(
            can_send_messages=False,
            can_send_audios=False,
            can_send_documents=False,
            can_send_photos=False,
            can_send_videos=False,
            can_send_video_notes=False,
            can_send_voice_notes=False,
            can_send_polls=False,
            can_send_other_messages=False,
            can_add_web_page_previews=False,
            can_react_to_messages=not getattr(settings, "lock_reactions", False),
        )

    # other_messages: استیکر / گیف / بازی / اینلاین
    other_ok = not (
        getattr(settings, "lock_stickers", False)
        or getattr(settings, "lock_gifs", False)
        or getattr(settings, "lock_games", False)
        or getattr(settings, "lock_inline", False)
    )

    return ChatPermissions(
        can_send_messages=True,
        can_send_photos=not getattr(settings, "lock_photos", False),
        can_send_videos=not getattr(settings, "lock_videos", False),
        can_send_video_notes=not getattr(settings, "lock_videos", False),
        can_send_voice_notes=not getattr(settings, "lock_voices", False),
        can_send_audios=not getattr(settings, "lock_voices", False),
        can_send_documents=not getattr(settings, "lock_documents", False),
        can_send_polls=not getattr(settings, "lock_polls", False),
        can_send_other_messages=other_ok,
        can_add_web_page_previews=not getattr(settings, "lock_links", False),
        can_react_to_messages=not getattr(settings, "lock_reactions", False),
    )


@router.message(
    F.chat.type.in_({"group", "supergroup"}),
    IsLockCommand(),
)
async def lock_command(message: Message, bot: Bot):
    if not message.from_user:
        return

    field, unlock = parse_lock(message.text or "")
    if not field:
        return

    try:
        sender = await bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return

    if sender.status not in ("creator", "administrator"):
        await message.reply("فقط ادمین‌ها و صاحب گروه می‌توانند قفل‌ها را تغییر دهند.")
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Group)
            .options(selectinload(Group.settings))
            .where(
                Group.chat_id == message.chat.id,
                Group.is_active == True,  # noqa: E712
            )
        )
        group = result.scalar_one_or_none()
        if not group or not group.settings:
            await message.reply("تنظیمات این گروه پیدا نشد.")
            return

        setattr(group.settings, field, not unlock)
        await session.commit()
        settings = group.settings

    labels = {
        "lock_links": "لینک",
        "lock_forwards": "فوروارد",
        "lock_photos": "عکس",
        "lock_videos": "ویدیو",
        "lock_voices": "ویس",
        "lock_stickers": "استیکر",
        "lock_gifs": "گیف",
        "lock_documents": "فایل",
        "lock_games": "بازی",
        "lock_inline": "اینلاین",
        "lock_reactions": "ری‌اکشن",
        "lock_polls": "نظر‌سنجی",
        "lock_locations": "لوکیشن",
        "lock_all": "گروه",
    }
    label = labels.get(field, field)

    try:
        if field == "lock_all":
            permissions = build_permissions_from_settings(settings, unlock_all=unlock)
        else:
            permissions = build_permissions_from_settings(settings, unlock_all=None)

        await bot.set_chat_permissions(message.chat.id, permissions=permissions)
        await message.reply(
            f"{'🔓' if unlock else '🔒'} قفل {label} "
            f"{'باز شد' if unlock else 'فعال شد'}."
        )
    except Exception as exc:
        # DB ذخیره شده؛ اگر مجوز API نخورد حداقل middleware اعمال می‌کند
        await message.reply(
            f"{'🔓' if unlock else '🔒'} قفل {label} در تنظیمات ذخیره شد "
            f"(اعمال مجوز تلگرام: {exc})."
        )