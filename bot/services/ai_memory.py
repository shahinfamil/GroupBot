"""حافظه کوتاه‌مدت گفتگوی AI به ازای هر کاربر در هر چت."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

MAX_MESSAGES = 12          # حدود ۶ رفت‌وبرگشت
TTL_SEC = 30 * 60          # ۳۰ دقیقه بدون پیام → پاک می‌شود

_memory: dict[str, dict[str, Any]] = {}
_redis = None
_redis_failed = False


def _key(chat_id: int, user_id: int) -> str:
    return f"ai_hist:{chat_id}:{user_id}"


async def _get_redis():
    global _redis, _redis_failed
    if _redis_failed:
        return None
    if _redis is not None:
        return _redis
    url = (getattr(settings, "REDIS_URL", None) or "").strip()
    if not url:
        _redis_failed = True
        return None
    try:
        import redis.asyncio as redis

        client = redis.from_url(url, decode_responses=True)
        await client.ping()
        _redis = client
        logger.info("ai_memory: using Redis")
        return _redis
    except Exception:
        logger.warning("ai_memory: Redis unavailable, using in-memory", exc_info=True)
        _redis_failed = True
        return None


async def get_history(chat_id: int, user_id: int) -> list[dict[str, str]]:
    key = _key(chat_id, user_id)
    r = await _get_redis()
    if r is not None:
        try:
            raw = await r.get(key)
            if not raw:
                return []
            data = json.loads(raw)
            return list(data.get("messages") or [])
        except Exception:
            logger.exception("ai_memory redis get failed")
            return []

    entry = _memory.get(key)
    if not entry:
        return []
    if time.time() - float(entry.get("ts") or 0) > TTL_SEC:
        _memory.pop(key, None)
        return []
    return list(entry.get("messages") or [])


async def append_turn(
    chat_id: int,
    user_id: int,
    user_text: str,
    model_text: str,
) -> None:
    user_text = (user_text or "").strip()
    model_text = (model_text or "").strip()
    if not user_text or not model_text:
        return

    messages = await get_history(chat_id, user_id)
    messages.append({"role": "user", "text": user_text[:2000]})
    messages.append({"role": "model", "text": model_text[:2000]})
    if len(messages) > MAX_MESSAGES:
        messages = messages[-MAX_MESSAGES:]

    key = _key(chat_id, user_id)
    payload = {"messages": messages, "ts": time.time()}

    r = await _get_redis()
    if r is not None:
        try:
            await r.set(key, json.dumps(payload, ensure_ascii=False), ex=TTL_SEC)
            return
        except Exception:
            logger.exception("ai_memory redis set failed")

    _memory[key] = payload


async def clear_history(chat_id: int, user_id: int) -> None:
    key = _key(chat_id, user_id)
    r = await _get_redis()
    if r is not None:
        try:
            await r.delete(key)
        except Exception:
            logger.exception("ai_memory redis delete failed")
    _memory.pop(key, None)