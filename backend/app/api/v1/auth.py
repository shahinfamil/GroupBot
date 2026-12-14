import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

from aiogram import Bot
from fastapi import APIRouter, HTTPException, status
from jose import jwt
from pydantic import BaseModel
from sqlalchemy import select

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest):
    if data.username != settings.ADMIN_USERNAME or data.password != settings.ADMIN_PASSWORD:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="نام کاربری یا رمز عبور اشتباه است")

    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": data.username, "exp": expire, "role": "admin"}
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return TokenResponse(access_token=token)


class TelegramLoginRequest(BaseModel):
    init_data: str


def validate_telegram_init_data(init_data: str) -> dict:
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "اطلاعات Telegram معتبر نیست")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(pairs.items())
    )
    secret_key = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "امضای Telegram نامعتبر است")

    auth_date = int(pairs.get("auth_date", "0") or 0)
    if not auth_date or time.time() - auth_date > 86400:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "اطلاعات ورود منقضی شده است")

    try:
        user = json.loads(pairs["user"])
        telegram_id = int(user["id"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "شناسه Telegram دریافت نشد")
    return {"telegram_id": telegram_id, "user": user}


@router.post("/telegram", response_model=TokenResponse)
async def telegram_login(data: TelegramLoginRequest):
    telegram_user = validate_telegram_init_data(data.init_data)
    telegram_id = telegram_user["telegram_id"]

    allowed_chat_ids: list[int] = []
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Group.chat_id).where(Group.is_active == True))
        chat_ids = list(result.scalars().all())

    async with Bot(settings.BOT_TOKEN).context() as bot:
        for chat_id in chat_ids:
            try:
                member = await bot.get_chat_member(chat_id, telegram_id)
                if getattr(member, "status", None) == "creator":
                    allowed_chat_ids.append(chat_id)
            except Exception:
                continue

    if not allowed_chat_ids:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "شما صاحب هیچ گروه فعالی نیستید")

    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": f"telegram:{telegram_id}",
        "exp": expire,
        "role": "group_owner",
        "allowed_chat_ids": allowed_chat_ids,
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return TokenResponse(access_token=token)
