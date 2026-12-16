import logging

from aiogram import Bot, F, Router
from aiogram.filters import Filter
from aiogram.types import ChatPermissions, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from bot.middlewares.settings import clear_settings_cache

router = Router()
logger = logging.getLogger(__name__)


def normalize(text: str) -> str:
    text = (text or "").strip().lower()
    if text.startswith("/"):
        text = text[1:].strip()
    if "@" in text:
        text = text.split("@", 1)[0].strip()
    return text.replace("‌", " ").strip()


LOCKS: dict[str, tuple[str, ...]] = {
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

LABELS = {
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

# قفل‌هایی که تلگرام با Permissions مستقیم پشتیبانی می‌کند
TELEGRAM_NATIVE_LOCKS = {
    "lock_all",
    "lock_photos",
    "lock_videos",
    "lock_voices",
    "lock_documents",
    "lock_polls",
    "lock_stickers",
    "lock_gifs",
    "lock_games",
    "lock_inline",
    "lock_reactions",
    "lock_links",  # فقط preview
}


def parse_lock(text: str) -> tuple[str | None, bool]:
    value = normalize(text)

    for close in ("قفل ", "بستن ", "lock ", "close ", "disable "):
        if value.startswith(close):
            target = normalize(value[len(close):])
            for field, aliases in LOCKS.items():
                if target in {normalize(a) for a in aliases}:
                    return field, False
            return None, False

    for open_prefix in ("باز کردن ", "بازکردن ", "باز ", "unlock ", "open ", "enable "):
        if value.startswith(open_prefix):
            target = normalize(value[len(open_prefix):])
            for field, aliases in LOCKS.items():
                if target in {normalize(a) for a in aliases}:
                    return field, True
            return None, False

    return None, False


class IsLockCommand(Filter):
    async def __call__(self, message: Message) -> bool:
        if not message.text:
            return False
        field, _ = parse_lock(message.text)
        return field is not None


def snapshot_flags(settings) -> dict[str, bool]:
    return {
        "lock_all": bool(settings.lock_all),
        "lock_photos": bool(settings.lock_photos),
        "lock_videos": bool(settings.lock_videos),
        "lock_voices": bool(settings.lock_voices),
        "lock_stickers": bool(settings.lock_stickers),
        "lock_gifs": bool(settings.lock_gifs),
        "lock_documents": bool(settings.lock_documents),
        "lock_links": bool(settings.lock_links),
        "lock_forwards": bool(settings.lock_forwards),
        "lock_polls": bool(settings.lock_polls),
        "lock_locations": bool(settings.lock_locations),
        "lock_games": bool(settings.lock_games),
        "lock_inline": bool(settings.lock_inline),
        "lock_reactions": bool(settings.lock_reactions),
    }


def build_telegram_permissions(flags: dict[str, bool], *, unlock_all: bool | None = None) -> ChatPermissions:
    """معادل صفحه Permissions گروه در تلگرام."""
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
            can_invite_users=True,
            can_pin_messages=False,
            can_change_info=False,
            can_manage_topics=False,
        )

    if unlock_all is False or flags.get("lock_all"):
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
            can_react_to_messages=not flags.get("lock_reactions", False),
            can_invite_users=False,
            can_pin_messages=False,
            can_change_info=False,
            can_manage_topics=False,
        )

    other_blocked = (
        flags.get("lock_stickers")
        or flags.get("lock_gifs")
        or flags.get("lock_games")
        or flags.get("lock_inline")
    )

    return ChatPermissions(
        can_send_messages=True,
        can_send_photos=not flags.get("lock_photos", False),
        can_send_videos=not flags.get("lock_videos", False),
        can_send_video_notes=not flags.get("lock_videos", False),
        can_send_voice_notes=not flags.get("lock_voices", False),
        can_send_audios=not flags.get("lock_voices", False),
        can_send_documents=not flags.get("lock_documents", False),
        can_send_polls=not flags.get("lock_polls", False),
        can_send_other_messages=not other_blocked,
        can_add_web_page_previews=not flags.get("lock_links", False),
        can_react_to_messages=not flags.get("lock_reactions", False),
        can_invite_users=True,
        can_pin_messages=False,
        can_change_info=False,
        can_manage_topics=False,
    )


@router.message(F.chat.type.in_({"group", "supergroup"}), IsLockCommand())
async def lock_command(message: Message, bot: Bot):
    if not message.from_user:
        return

    field, unlock = parse_lock(message.text or "")
    if not field:
        return

    try:
        member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    except Exception:
        return

    if member.status not in ("creator", "administrator"):
        await message.reply("فقط ادمین‌ها می‌توانند قفل‌ها را تغییر دهند.")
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
        await session.flush()
        flags = snapshot_flags(group.settings)
        await session.commit()

    clear_settings_cache(message.chat.id)
    label = LABELS.get(field, field)

    # همیشه کل Permissions را از روی همه فلگ‌ها می‌سازیم
    permissions = build_telegram_permissions(
        flags,
        unlock_all=unlock if field == "lock_all" else None,
    )

    try:
        await bot.set_chat_permissions(message.chat.id, permissions=permissions,
    use_independent_chat_permissions=True)
    except Exception as exc:
        logger.exception("set_chat_permissions failed chat=%s", message.chat.id)
        await message.reply(
            f"{'🔓' if unlock else '🔒'} قفل {label} در دیتابیس ذخیره شد، "
            f"ولی تلگرام مجوز را اعمال نکرد.\n"
            f"ربات باید ادمین باشد و دسترسی Ban users / Restrict members داشته باشد.\n"
            f"<code>{exc}</code>",
            parse_mode="HTML",
        )
        return

    # تأیید از خود تلگرام
    try:
        if field == "lock_all":
            permissions = build_telegram_permissions(flags, unlock_all=unlock)
        else:
            permissions = build_telegram_permissions(flags, unlock_all=None)

        await bot.set_chat_permissions(
            message.chat.id,
            permissions=permissions,
            use_independent_chat_permissions=True,
        )
    except Exception as exc:
        logger.exception("set_chat_permissions failed chat=%s", message.chat.id)
        await message.reply(
            f"{'🔓' if unlock else '🔒'} قفل {label} در دیتابیس ذخیره شد، "
            f"ولی تلگرام مجوز را اعمال نکرد.\n"
            f"ربات باید ادمین باشد و دسترسی Ban users داشته باشد.\n"
            f"<code>{exc}</code>",
            parse_mode="HTML",
        )
        return

    try:
        chat = await bot.get_chat(message.chat.id)
        p = chat.permissions
        verify = (
            f"\n\nوضعیت مجوز گروه:\n"
            f"• پیام: {getattr(p, 'can_send_messages', None)}\n"
            f"• عکس: {getattr(p, 'can_send_photos', None)}\n"
            f"• ویدیو: {getattr(p, 'can_send_videos', None)}\n"
            f"• فایل: {getattr(p, 'can_send_documents', None)}\n"
            f"• ویس: {getattr(p, 'can_send_voice_notes', None)}\n"
            f"• سایر (استیکر/گیف/...): {getattr(p, 'can_send_other_messages', None)}\n"
            f"• ری‌اکشن: {getattr(p, 'can_react_to_messages', None)}\n"
            f"• پیش‌نمایش لینک: {getattr(p, 'can_add_web_page_previews', None)}"
        )
    except Exception:
        verify = ""

    await message.reply(
        f"{'🔓' if unlock else '🔒'} قفل {label} "
        f"{'باز شد' if unlock else 'فعال شد'}."
        f"{verify}"
    )