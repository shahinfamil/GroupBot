from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from bot.userbot import start_missing_group_extractions

router = Router()


def extraction_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📚 استخراج تاریخچه پیام‌ها", callback_data="extract:history")],
            [InlineKeyboardButton(text="📅 استخراج تاریخ عضویت‌ها", callback_data="extract:join_dates")],
            [InlineKeyboardButton(text="🚀 شروع همه موارد باقی‌مانده", callback_data="extract:all")],
        ]
    )


async def _is_group_admin(bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("creator", "administrator")
    except Exception:
        return False


@router.message(Command("extract"))
async def show_extraction_panel(message: Message, bot):
    if message.chat.type not in ("group", "supergroup"):
        await message.answer("این دستور را داخل گروه اجرا کنید.")
        return
    if not message.from_user or not await _is_group_admin(bot, message.chat.id, message.from_user.id):
        await message.answer("فقط ادمین‌های گروه می‌توانند استخراج را اجرا کنند.")
        return

    await message.answer(
        "🛠 <b>استخراج اطلاعات گروه</b>\n"
        "هر دکمه فقط داده‌های استخراج‌نشده را شروع می‌کند؛ اگر استخراج قبلاً کامل شده باشد، دوباره اجرا نمی‌شود.",
        reply_markup=extraction_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("extract:"))
async def run_extraction_from_button(callback: CallbackQuery, bot):
    message = callback.message
    if not message or message.chat.type not in ("group", "supergroup"):
        await callback.answer("این دکمه فقط داخل گروه قابل استفاده است.", show_alert=True)
        return
    if not await _is_group_admin(bot, message.chat.id, callback.from_user.id):
        await callback.answer("فقط ادمین گروه می‌تواند استخراج را اجرا کند.", show_alert=True)
        return

    extraction = (callback.data or "").partition(":")[2]
    result = await start_missing_group_extractions(message.chat.id, extraction)
    if not result.get("ok"):
        await callback.answer(result.get("error", "اجرای استخراج ناموفق بود."), show_alert=True)
        return

    labels = {"history": "تاریخچه پیام‌ها", "join_dates": "تاریخ عضویت اعضا"}
    lines = ["🛠 <b>وضعیت استخراج</b>"]
    if result["started"]:
        lines.append("▶️ شروع شد: " + "، ".join(labels[item] for item in result["started"]))
    if result["running"]:
        lines.append("⏳ در حال اجراست: " + "، ".join(labels[item] for item in result["running"]))
    if result["already_done"]:
        lines.append("✅ قبلاً کامل شده: " + "، ".join(labels[item] for item in result["already_done"]))
    if not result["started"] and not result["running"] and not result["already_done"]:
        lines.append("✅ موردی برای استخراج باقی نمانده است.")

    await callback.answer("درخواست بررسی شد.")
    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
    )