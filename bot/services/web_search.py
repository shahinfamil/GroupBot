import logging
from typing import Optional

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)


async def tavily_search(query: str, max_results: int = 5) -> str:
    """جستجوی وب با Tavily؛ متن آمادهٔ تزریق به پرامپت برمی‌گرداند."""
    api_key = (getattr(settings, "TAVILY_API_KEY", None) or "").strip()
    if not api_key:
        return ""

    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "include_answer": False,
        "max_results": max_results,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post("https://api.tavily.com/search", json=payload)
            if resp.status_code >= 400:
                logger.warning("Tavily HTTP %s: %s", resp.status_code, resp.text[:300])
                return ""
            data = resp.json()
    except Exception:
        logger.exception("Tavily request failed")
        return ""

    results = data.get("results") or []
    if not results:
        return ""

    lines = []
    for i, item in enumerate(results[:max_results], 1):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        content = (item.get("content") or "").strip()
        if len(content) > 400:
            content = content[:400] + "…"
        lines.append(f"{i}. {title}\n{content}\nمنبع: {url}")

    return "\n\n".join(lines)


def needs_web_search(prompt: str) -> bool:
    """سوال‌هایی که احتمالاً به وب نیاز دارند (غیر از فقط چت معمولی)."""
    p = (prompt or "").strip().lower()
    if len(p) < 4:
        return False
    keys = (
        "کیه", "کیست", "چیه", "چیست", "کی بود", "چه سال", "چند",
        "آلبوم", "البوم", "ترک", "آهنگ", "اهنگ", "ترانه",
        "شاهین", "نجفی", "خبر", "امروز", "الان",
        "قیمت", "نتیجه", "مسابقه", "فیلم", "سریال",
        "who", "what", "when", "album", "song", "track",
        "؟", "?",
    )
    return any(k in p for k in keys)