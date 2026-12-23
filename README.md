# SHN Group Bot

پنل مدیریت و ربات تلگرام برای مدیریت گروه، امتیازها، قفل‌ها، اخطارها و آمار اعضا.

## اجرای محلی

۱. PostgreSQL را اجرا کنید و `.env` را از `.env.example` بسازید.
۲. نصب وابستگی‌ها:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

۳. مهاجرت و اجرای API:

```powershell
venv\Scripts\python.exe -m alembic upgrade head
venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

۴. اجرای ربات در ترمینال دیگری:

```powershell
venv\Scripts\python.exe -m bot.main
```

برای استخراج تاریخچه پیام‌ها و تاریخ عضویت اعضای یک گروه، ابتدا در گروه دستور `/sync` و سپس دکمه استخراج را بزنید؛ یا دستور `/extract` را اجرا کنید. این قابلیت فقط برای ادمین‌های گروه است و فقط استخراج‌های انجام‌نشده را شروع می‌کند. یوزربات و تنظیمات `TELEGRAM_API_ID` و `TELEGRAM_API_HASH` باید فعال باشند.

## Railway

این پروژه بهتر است به‌صورت دو سرویس جدا اجرا شود:

- **Web/API:** PostgreSQL و متغیرهای زیر را دریافت کند.
- **Worker:** فقط فرمان `python -m bot.main` را اجرا کند و دقیقاً یک replica داشته باشد.

در هر دو سرویس این متغیرها را تنظیم کنید:

- `DATABASE_URL`
- `BOT_TOKEN`
- `JWT_SECRET` — حداقل ۳۲ کاراکتر تصادفی
- `ADMIN_USERNAME`
- `ADMIN_PASSWORD` — رمز قوی و متفاوت از مقدارهای پیش‌فرض
- `ENVIRONMENT=production`
- `CORS_ORIGINS` — دامنه‌های پنل، بدون `/` اضافی
- `OWNER_IDS` — شناسه‌های عددی مالک‌ها، جداشده با کاما

اختیاری و مخصوص Worker:

- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `USERBOT_SESSION_NAME`
- `USERBOT_ENABLED`

فرمان سرویس API:

```sh
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT
```

فرمان Worker:

```sh
python -m bot.main
```

فایل `railway.json` مهاجرت را قبل از استقرار API با `python -m alembic upgrade head` اجرا می‌کند. همچنین health check روی `/health` تنظیم شده است.

یک PostgreSQL Railway را به هر دو سرویس وصل کنید. `DATABASE_URL` می‌تواند فرمت `postgresql://` یا `postgres://` Railway باشد؛ پروژه به‌صورت خودکار برای asyncpg تبدیل می‌کند.

فایل session تلگرام (`*.session`) نباید به repository، artifact یا تصویر Docker اضافه شود. برای راه‌اندازی اولیه، عملیات userbot را در محیط امن انجام دهید.

## ngrok برای تست محلی

```sh
ngrok http 8000
```
"# GroupBot" 
