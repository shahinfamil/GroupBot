import logging
import re
from enum import Enum

import httpx

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

YOU_SEARCH_URL = "https://ydc-index.io/v1/search"
YOU_RESEARCH_URL = "https://api.you.com/v1/research"


class WebRoute(str, Enum):
    """مسیر اطلاعات وب برای پیام کاربر."""

    OPINION = "opinion"  # فقط مدل — بدون سرچ
    SEARCH = "search"  # You Search (ارزان)
    RESEARCH = "research"  # You Research (گران‌تر)


CMD_RESEARCH = re.compile(r"^\s*/research\b", re.I)
CMD_SEARCH = re.compile(r"^\s*/search\b", re.I)
CMD_ASK = re.compile(r"^\s*/ask\b", re.I)

RESEARCH_HINTS = (
    "تحقیق کن",
    "بررسی کن با منبع",
    "با منبع بررسی",
    "جمع‌بندی کن از منابع",
    "deep research",
    "research کن",
)

OPINION_HINTS = (
    "نظرت",
    "به نظرت",
    "فکر می‌کنی",
    "از دید تو",
    "تحلیل خودت",
    "بدون سرچ",
    "خودت بگو",
    "نظر هوش مصنوعی",
)

FACT_HINTS = (
    "آخرین",
    "امروز",
    "الان",
    "جدید",
    "خبر",
    "قیمت",
    "نرخ",
    "آمار",
    "نتیجه",
    "جدول",
    "چه کسی برد",
    "کی منتشر",
    "تاریخ انتشار",
    "چند شد",
    "چقدر است",
    "کیه",
    "کیست",
    "چیه",
    "چیست",
    "کی بود",
    "چه سال",
    "who is",
    "what is",
    "when did",
    "latest",
    "news",
    "price",
)


def strip_web_command(text: str) -> str:
    return re.sub(r"^\s*/\w+\s*", "", text or "", count=1).strip()


def route_web(prompt: str) -> WebRoute:
    """
    پیش‌فرض: opinion (نظر مدل، بدون هزینه سرچ).
    Search فقط وقتی به اطلاعات نیاز است.
    Research فقط با دستور/عبارت صریح تحقیق.
    """
    t = (prompt or "").strip()
    low = t.lower()

    if CMD_RESEARCH.search(t):
        return WebRoute.RESEARCH
    if CMD_SEARCH.search(t):
        return WebRoute.SEARCH
    if CMD_ASK.search(t):
        return WebRoute.OPINION

    if any(h in low for h in RESEARCH_HINTS) or any(h in t for h in RESEARCH_HINTS):
        return WebRoute.RESEARCH

    if any(h in t for h in OPINION_HINTS):
        return WebRoute.OPINION

    if any(h in t for h in FACT_HINTS) or any(h in low for h in FACT_HINTS):
        return WebRoute.SEARCH

    return WebRoute.OPINION


def needs_web_search(prompt: str) -> bool:
    """True اگر Search یا Research لازم باشد."""
    return route_web(prompt) in (WebRoute.SEARCH, WebRoute.RESEARCH)


def _you_key() -> str:
    return (getattr(settings, "YOU_API_KEY", None) or "").strip()


def _you_headers() -> dict:
    return {
        "Content-Type": "application/json",
        "X-API-Key": _you_key(),
    }


def _web_enabled() -> bool:
    return bool(getattr(settings, "AI_WEB_SEARCH_ENABLED", True))


async def you_search(query: str, count: int = 8) -> str:
    """You.com Web Search — ارزان. خروجی متن برای system prompt."""
    if not _you_key():
        logger.warning("YOU_API_KEY is empty; skip search")
        return ""

    payload = {
        "query": query,
        "count": max(1, min(count, 20)),
        "language": "FA",
        "country": "IR",
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                YOU_SEARCH_URL,
                headers=_you_headers(),
                json=payload,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "You search HTTP %s: %s",
                    resp.status_code,
                    resp.text[:400],
                )
                return ""
            data = resp.json()
    except Exception:
        logger.exception("You search failed")
        return ""

    return _format_you_search(data)


def _format_you_search(data: dict) -> str:
    results = []
    root = data.get("results") or data
    if isinstance(root, dict):
        web = root.get("web") or root.get("hits") or root.get("organic") or []
        if not web and isinstance(root.get("results"), list):
            web = root["results"]
    elif isinstance(root, list):
        web = root
    else:
        web = []

    for i, item in enumerate(web[:8], 1):
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or item.get("name") or "").strip()
        url = (item.get("url") or item.get("link") or "").strip()
        snippet = (
            item.get("snippet")
            or item.get("description")
            or item.get("text")
            or item.get("summary")
            or ""
        )
        if isinstance(snippet, list):
            snippet = " ".join(str(x) for x in snippet)
        snippet = str(snippet).strip()
        if len(snippet) > 450:
            snippet = snippet[:450] + "…"
        highlights = item.get("highlights") or []
        if not snippet and highlights:
            snippet = " | ".join(str(h) for h in highlights[:3])[:450]
        results.append(f"{i}. {title}\n{snippet}\nمنبع: {url}")

    if not results:
        return ""
    return "\n\n".join(results)[:6000]


async def you_research(query: str, effort: str = "lite") -> str:
    """
    You.com Research — فقط برای تحقیق عمیق.
    effort: lite | standard | deep
    اگر Research شکست بخورد، به Search برمی‌گردد.
    """
    if not _you_key():
        logger.warning("YOU_API_KEY is empty; skip research")
        return ""

    effort = (effort or "lite").strip().lower()
    if effort not in ("lite", "standard", "deep", "exhaustive"):
        effort = "lite"

    payload = {
        "input": query,
        "research_effort": effort,
    }
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                YOU_RESEARCH_URL,
                headers=_you_headers(),
                json=payload,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "You research HTTP %s: %s",
                    resp.status_code,
                    resp.text[:400],
                )
                return await you_search(query)

            data = resp.json()
    except Exception:
        logger.exception("You research failed")
        return await you_search(query)

    text = _format_you_research(data)
    if text:
        return text
    return await you_search(query)


def _format_you_research(data: dict) -> str:
    if not isinstance(data, dict):
        return ""

    output = data.get("output")
    content = ""
    if isinstance(output, str):
        content = output.strip()
    elif isinstance(output, dict):
        content = (
            output.get("content")
            or output.get("answer")
            or output.get("text")
            or output.get("report")
            or ""
        )
        if isinstance(content, str):
            content = content.strip()
        else:
            content = ""

    if not content:
        for key in ("answer", "result", "report", "content", "text"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                content = val.strip()
                break

    sources = []
    src_list = data.get("sources") or data.get("citations") or []
    if isinstance(output, dict) and not src_list:
        src_list = output.get("sources") or output.get("citations") or []

    for i, s in enumerate(src_list[:8], 1):
        if isinstance(s, str) and s.strip():
            sources.append(f"{i}. {s.strip()}")
        elif isinstance(s, dict):
            title = (s.get("title") or "").strip()
            url = (s.get("url") or s.get("link") or "").strip()
            line = f"{i}. {title} — {url}".strip(" —")
            if line != f"{i}.":
                sources.append(line)

    parts = []
    if content:
        parts.append(content[:5500])
    if sources:
        parts.append("منابع:\n" + "\n".join(sources))
    return "\n\n".join(parts)[:6000]


async def fetch_web_context(prompt: str) -> str:
    """
    بر اساس route مناسب، context وب از You.com می‌آورد.
    opinion → رشته خالی
    search → You Search
    research → You Research lite
    """
    if not _web_enabled():
        return ""

    if not _you_key():
        logger.warning("YOU_API_KEY missing; web context skipped")
        return ""

    route = route_web(prompt)
    query = strip_web_command(prompt) or prompt

    if route == WebRoute.OPINION:
        return ""

    if route == WebRoute.RESEARCH:
        text = await you_research(query, effort="lite")
        if text:
            return (
                "[گزارش تحقیق وب You Research — مبنای واقعیت‌ها]\n\n"
                + text
            )
        return ""

    # SEARCH
    text = await you_search(query)
    if text:
        return (
            "[نتایج سرچ وب You Search — مبنای واقعیت‌ها]\n\n"
            + text
        )
    return ""