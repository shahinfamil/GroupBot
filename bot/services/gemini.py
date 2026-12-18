import logging
from typing import Tuple

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

# (موفق؟, متن_جواب_یا_کد_خطا)
# کدهای خطا: no_key | rate_limit | http_error | network | empty | blocked
async def ask_gemini(user_text: str, system_prompt: str = "") -> Tuple[bool, str]:
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        logger.error("GEMINI_API_KEY is empty on this service")
        return False, "no_key"

    model = (settings.GEMINI_MODEL or "gemini-2.0-flash").strip()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )

    payload: dict = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_text}],
            }
        ],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 1024,
        },
    }
    if system_prompt.strip():
        payload["systemInstruction"] = {
            "parts": [{"text": system_prompt.strip()}]
        }

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            body_preview = resp.text[:500]
            if resp.status_code == 429:
                logger.warning("Gemini 429: %s", body_preview)
                return False, "rate_limit"
            if resp.status_code >= 400:
                logger.warning(
                    "Gemini HTTP %s model=%s body=%s",
                    resp.status_code,
                    model,
                    body_preview,
                )
                return False, "http_error"
            data = resp.json()
    except Exception:
        logger.exception("Gemini network/request failed model=%s", model)
        return False, "network"

    # بلاک ایمنی / بدون کاندید
    candidates = data.get("candidates") or []
    if not candidates:
        logger.warning("Gemini no candidates: %s", str(data)[:400])
        return False, "blocked"

    try:
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            return False, "empty"
        return True, text
    except Exception:
        logger.warning("Gemini parse error: %s", str(data)[:400])
        return False, "empty"