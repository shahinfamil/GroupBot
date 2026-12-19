import logging
from typing import List, Optional, Tuple

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)


async def ask_gemini(
    user_text: str,
    system_prompt: str = "",
    history: Optional[List[dict]] = None,
) -> Tuple[bool, str]:
    """
    history: [{role: "user"|"model", text: "..."}]
    """
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        logger.error("GEMINI_API_KEY is empty on this service")
        return False, "no_key"

    model = (settings.GEMINI_MODEL or "gemini-2.0-flash").strip()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )

    contents: list[dict] = []
    for turn in history or []:
        role = (turn.get("role") or "").strip()
        text = (turn.get("text") or "").strip()
        if not text:
            continue
        if role not in ("user", "model"):
            role = "model" if role in ("assistant", "bot") else "user"
        contents.append({"role": role, "parts": [{"text": text}]})

    contents.append({"role": "user", "parts": [{"text": user_text}]})

    while contents and contents[0]["role"] != "user":
        contents.pop(0)

    payload: dict = {
        "contents": contents,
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