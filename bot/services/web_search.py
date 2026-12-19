import asyncio
import logging

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

TAVILY_BASE = "https://api.tavily.com"


def _headers(api_key: str) -> dict:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }


async def tavily_research(query: str, timeout_sec: float = 90.0) -> str:
    """
    Tavily Research Agent — گزارش چندمنبعی.
    اگر طول کشید یا خطا داد، رشته خالی برمی‌گرداند.
    """
    api_key = (getattr(settings, "TAVILY_API_KEY", None) or "").strip()
    if not api_key:
        return ""

    headers = _headers(api_key)
    payload = {
        "input": query,
        "model": "mini",          # سریع‌تر و ارزان‌تر از pro
        "stream": False,
        "output_length": "short",
        "citation_format": "numbered",
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{TAVILY_BASE}/research",
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "Tavily research create HTTP %s: %s",
                    resp.status_code,
                    resp.text[:400],
                )
                return await tavily_search_fallback(query)

            data = resp.json()
            # بعضی پاسخ‌ها همان لحظه کامل‌اند
            content = _extract_research_text(data)
            if content:
                return content

            request_id = data.get("request_id") or data.get("id")
            if not request_id:
                logger.warning("Tavily research no request_id: %s", str(data)[:300])
                return await tavily_search_fallback(query)

            # polling تا تمام شدن
            deadline = asyncio.get_event_loop().time() + timeout_sec
            while asyncio.get_event_loop().time() < deadline:
                await asyncio.sleep(2.5)
                r = await client.get(
                    f"{TAVILY_BASE}/research/{request_id}",
                    headers=headers,
                )
                if r.status_code >= 400:
                    logger.warning("Tavily research poll HTTP %s", r.status_code)
                    break
                body = r.json()
                status = (body.get("status") or "").lower()
                content = _extract_research_text(body)
                if status in ("completed", "complete", "success", "done") or content:
                    if content:
                        return content
                    if status in ("completed", "complete", "success", "done"):
                        break
                if status in ("failed", "error"):
                    logger.warning("Tavily research failed: %s", str(body)[:300])
                    break

    except Exception:
        logger.exception("Tavily research failed")
        return await tavily_search_fallback(query)

    return await tavily_search_fallback(query)


def _extract_research_text(data: dict) -> str:
    if not isinstance(data, dict):
        return ""
    for key in ("output", "result", "report", "content", "answer", "text"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:6000]
        if isinstance(val, dict):
            for k2 in ("content", "text", "report", "answer"):
                v2 = val.get(k2)
                if isinstance(v2, str) and v2.strip():
                    return v2.strip()[:6000]
    # بعضی ساختارها: choices / messages
    if data.get("choices"):
        try:
            return data["choices"][0]["message"]["content"][:6000]
        except Exception:
            pass
    return ""


async def tavily_search_fallback(query: str, max_results: int = 6) -> str:
    """اگر Research در دسترس نبود، Search پیشرفته."""
    api_key = (getattr(settings, "TAVILY_API_KEY", None) or "").strip()
    if not api_key:
        return ""

    payload = {
        "query": query,
        "search_depth": "advanced",
        "include_answer": True,
        "max_results": max_results,
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                f"{TAVILY_BASE}/search",
                headers=_headers(api_key),
                json=payload,
            )
            if resp.status_code >= 400:
                logger.warning("Tavily search HTTP %s: %s", resp.status_code, resp.text[:300])
                return ""
            data = resp.json()
    except Exception:
        logger.exception("Tavily search failed")
        return ""

    parts: list[str] = []
    answer = (data.get("answer") or "").strip()
    if answer:
        parts.append(f"خلاصه Tavily:\n{answer}")

    for i, item in enumerate((data.get("results") or [])[:max_results], 1):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        content = (item.get("content") or "").strip()
        if len(content) > 450:
            content = content[:450] + "…"
        parts.append(f"{i}. {title}\n{content}\nمنبع: {url}")

    return "\n\n".join(parts)[:6000]


def needs_web_search(prompt: str) -> bool:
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