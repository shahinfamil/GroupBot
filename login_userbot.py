"""ساخت session یوزربات — فقط یک‌بار روی سیستم خودت اجرا شود."""
import asyncio
import os

from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv()

API_ID = int(os.getenv("TELEGRAM_API_ID") or 0)
API_HASH = os.getenv("TELEGRAM_API_HASH") or ""
SESSION_NAME = os.getenv("USERBOT_SESSION_NAME") or "shn_userbot"
PHONE = os.getenv("USERBOT_PHONE") or ""


async def main():
    if not API_ID or not API_HASH:
        print("TELEGRAM_API_ID و TELEGRAM_API_HASH را در .env بگذار.")
        return

    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
    await client.connect()

    if not await client.is_user_authorized():
        if not PHONE:
            phone = input("شماره تلفن با کد کشور (مثلاً +98912...): ").strip()
        else:
            phone = PHONE
        await client.send_code_request(phone)
        code = input("کد تلگرام: ").strip()
        try:
            await client.sign_in(phone, code)
        except Exception:
            # اگر 2FA داری
            password = input("رمز دو مرحله‌ای (2FA): ").strip()
            await client.sign_in(password=password)

    me = await client.get_me()
    print(f"OK — لاگین شد: {me.id} @{me.username}")
    print(f"فایل session: {SESSION_NAME}.session")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())