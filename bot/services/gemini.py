import logging

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)


async def ask_gemini(user_text: str, system_prompt: str = "") -> str:
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        return "کلید Gemini تنظیم نشده است."

    model = (settings.GEMINI_MODEL or "gemini-2.0-flash").strip()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )

    contents = []
    if system_prompt:
        contents.append(
            {
                "role": "user",
                "parts": [{"text": f"[دستور سیستم]\n{system_prompt}\n\n[پیام کاربر]\n{user_text}"}],
            }
        )
    else:
        contents.append({"role": "user", "parts": [{"text": user_text}]})

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 1024,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 429:
                return "الان سهمیه سرویس هوش مصنوعی پر است. کمی بعد دوباره تلاش کن."
            if resp.status_code >= 400:
                logger.warning("Gemini error %s: %s", resp.status_code, resp.text[:300])
                return "خطا در ارتباط با هوش مصنوعی. بعداً دوباره تلاش کن."
            data = resp.json()
    except Exception:
        logger.exception("Gemini request failed")
        return "خطا در ارتباط با هوش مصنوعی."

    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or "پاسخی دریافت نشد."
    except Exception:
        logger.warning("Gemini bad response: %s", str(data)[:300])
        return "پاسخ نامعتبر از هوش مصنوعی."