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
            target = normalize(value[len(close):])
            unlock = False
            break
    else:
        unlock = True
        target = None
        for open_prefix in ("باز کردن ", "بازکردن ", "باز ", "unlock ", "open ", "enable "):
            if value.startswith(open_prefix):
                target = normalize(value[len(open_prefix):])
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
                Group.is_active == True,
            )
        )
        group = result.scalar_one_or_none()
        if not group or not group.settings:
            await message.reply("تنظیمات این گروه پیدا نشد.")
            return

        setattr(group.settings, field, not unlock)
        await session.commit()

    if field == "lock_all":
        try:
            permissions = ChatPermissions(
                can_send_messages=unlock,
                can_send_audios=unlock,
                can_send_documents=unlock,
                can_send_photos=unlock,
                can_send_videos=unlock,
                can_send_video_notes=unlock,
                can_send_voice_notes=unlock,
                can_send_polls=unlock,
                can_send_other_messages=unlock,
                can_add_web_page_previews=unlock,
            )
            await bot.set_chat_permissions(message.chat.id, permissions=permissions)
            await message.reply(
                "🔓 گروه با موفقیت باز شد." if unlock else "🔒 گروه با موفقیت قفل شد."
            )
        except Exception as exc:
            await message.reply(f"❌ محدودیت گروه اعمال نشد: {exc}")
        return

    if field == "lock_reactions":
        try:
            chat = await bot.get_chat(message.chat.id)
            current = chat.permissions
            if current:
                permissions = current.model_copy(update={"can_react_to_messages": unlock})
                await bot.set_chat_permissions(message.chat.id, permissions=permissions)
            await message.reply(
                "🔓 ری‌اکشن باز شد." if unlock else "🔒 ری‌اکشن غیرفعال شد."
            )
        except Exception as exc:
            await message.reply(f"❌ مجوز ری‌اکشن اعمال نشد: {exc}")
        return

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
        "lock_polls": "نظر‌سنجی",
        "lock_locations": "لوکیشن",
    }
    await message.reply(
        f"{'🔓' if unlock else '🔒'} قفل {labels.get(field, field)} "
        f"{'باز شد' if unlock else 'فعال شد'}."
    )