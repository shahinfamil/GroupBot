import logging
import re
import time
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

WIKI_API = "https://fa.wikipedia.org/w/api.php"
PAGE_TITLE = "شاهین_نجفی"
USER_AGENT = "ShnGroupBot/1.0 (Telegram bot; wiki context for AI)"

_cache_text: Optional[str] = None
_cache_at: float = 0.0
CACHE_TTL_SEC = 6 * 60 * 60  # ۶ ساعت


def _clean_wikitext(text: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<ref[^>]*>[\s\S]*?</ref>", " ", text, flags=re.I)
    text = re.sub(r"<ref[^/]*/>", " ", text, flags=re.I)
    # قالب‌های ساده یک‌خطی
    for _ in range(5):
        n = re.sub(r"\{\{[^{}]*\}\}", " ", text)
        if n == text:
            break
        text = n
    text = re.sub(r"\[\[([^|\]]*\|)?([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[https?://[^\s\]]+\s+([^\]]+)\]", r"\1", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"={2,}\s*", "\n", text)
    text = re.sub(r"^\*\s*", "• ", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _extract_discography(wikitext: str) -> str:
    m = re.search(r"={2,3}\s*ترانه‌شناسی\s*={2,3}", wikitext)
    if not m:
        return ""
    start = m.start()
    rest = wikitext[m.end() :]
    # تا هدینگ سطح ۲ بعدی
    m2 = re.search(r"\n={2}[^=]", rest)
    end = m.end() + (m2.start() if m2 else min(len(rest), 12000))
    section = wikitext[start:end]
    return _clean_wikitext(section)


async def fetch_shahin_discography(force: bool = False) -> str:
    """متن بخش ترانه‌شناسی ویکی‌پدیای فارسی شاهین نجفی (با کش)."""
    global _cache_text, _cache_at

    now = time.time()
    if not force and _cache_text and (now - _cache_at) < CACHE_TTL_SEC:
        return _cache_text

    params = {
        "action": "parse",
        "page": PAGE_TITLE,
        "prop": "wikitext",
        "format": "json",
        "redirects": "1",
    }
    try:
        async with httpx.AsyncClient(
            timeout=25.0,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.get(WIKI_API, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        logger.exception("wiki fetch failed")
        return _cache_text or ""

    wikitext = (
        data.get("parse", {})
        .get("wikitext", {})
        .get("*", "")
    )
    if not wikitext:
        return _cache_text or ""

    text = _extract_discography(wikitext)
    if not text:
        logger.warning("discography section not found on wiki page")
        return _cache_text or ""

    # محدودیت طول برای پرامپت
    if len(text) > 6000:
        text = text[:6000] + "\n…"

    _cache_text = text
    _cache_at = now
    logger.info("wiki discography cached, len=%s", len(text))
    return text


def looks_music_related(prompt: str) -> bool:
    p = (prompt or "").lower()
    keys = (
        "آلبوم",
        "البوم",
        "ترک",
        "آهنگ",
        "اهنگ",
        "ترانه",
        "دیسکوگرافی",
        "شاهین",
        "نجفی",
        "singles",
        "album",
        "track",
        "با موهایم",
        "با موهايم",
    )
    return any(k in p for k in keys)


def build_context_block(discography: str) -> str:
    if not discography:
        return (
            "[منبع آلبوم/ترک در دسترس نیست]\n"
            "اگر لیست آلبوم را نداری بگو الان نمی‌توانم از منبع معتبر بخوانم؛ چیزی از حافظه اختراع نکن."
        )
    return (
        "[منبع معتبر — بخش ترانه‌شناسی ویکی‌پدیای فارسی شاهین نجفی]\n"
        "فقط برای نام آلبوم و ترک از این متن استفاده کن.\n"
        "اگر چیزی در این متن نبود بگو در منبع نیست؛ از خودت آلبوم/ترک نساز.\n"
        "اگر نام تقریبی بود، نزدیک‌ترین نام درست داخل همین متن را بگو.\n\n"
        f"{discography}"
    )