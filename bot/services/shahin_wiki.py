import logging
import re
import time
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

WIKI_API = "https://fa.wikipedia.org/w/api.php"
USER_AGENT = (
    "ShnGroupBot/1.0 (Telegram group bot; "
    "https://github.com/shahinfamil/GroupBot; wiki context)"
)

# اگر API ویکی از سرور در دسترس نبود، حداقل این لیست استفاده شود
FALLBACK_DISCOGRAPHY = """
ترانه‌شناسی شاهین نجفی — آلبوم‌ها (منبع پشتیبان بر اساس ویکی‌پدیا):
• ما مرد نیستیم (۱۳۸۷)
• توهم (۱۳۸۸)
• سال خون (۱۳۸۹)
• هیچ هیچ هیچ (۱۳۹۰)
• ترامادول (۱۳۹۲)
• ۱۴۱۴ (۱۳۹۳)
• ص (۱۳۹۴)
• رادیکال (۱۳۹۵)
• متافریجین (۱۳۹۶)
• جنس سوم (۱۳۹۷)
• مقدس و خشونت (۱۳۹۸)
• چل (۱۳۹۸)
• سیگما (۱۴۰۱)
""".strip()

_cache_text: Optional[str] = None
_cache_at: float = 0.0
CACHE_TTL_SEC = 6 * 60 * 60


def _clean_wikitext(text: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<ref[^>]*>[\s\S]*?</ref>", " ", text, flags=re.I)
    text = re.sub(r"<ref[^/]*/>", " ", text, flags=re.I)
    # حذف قالب‌های تو در تو (چند دور)
    for _ in range(12):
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
    if m:
        rest = wikitext[m.end() :]
        m2 = re.search(r"\n={2}[^=]", rest)
        end = m.end() + (m2.start() if m2 else min(len(rest), 12000))
        return _clean_wikitext(wikitext[m.start() : end])

    # صفحه اختصاصی ترانه‌شناسی: کل متن تمیز
    if "آلبوم" in wikitext or "ما مرد نیستیم" in wikitext:
        cleaned = _clean_wikitext(wikitext)
        if len(cleaned) > 8000:
            cleaned = cleaned[:8000] + "\n…"
        return cleaned
    return ""


async def _fetch_wikitext(page: str) -> str:
    params = {
        "action": "parse",
        "page": page,
        "prop": "wikitext",
        "format": "json",
        "redirects": "1",
    }
    async with httpx.AsyncClient(
        timeout=25.0,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    ) as client:
        resp = await client.get(WIKI_API, params=params)
        resp.raise_for_status()
        data = resp.json()
    return data.get("parse", {}).get("wikitext", {}).get("*", "") or ""


async def fetch_shahin_discography(force: bool = False) -> str:
    """بخش ترانه‌شناسی؛ در صورت شکست شبکه، لیست پشتیبان."""
    global _cache_text, _cache_at

    now = time.time()
    if not force and _cache_text and (now - _cache_at) < CACHE_TTL_SEC:
        return _cache_text

    text = ""
    for page in ("شاهین_نجفی", "ترانه‌شناسی_شاهین_نجفی"):
        try:
            wikitext = await _fetch_wikitext(page)
            if not wikitext:
                continue
            extracted = _extract_discography(wikitext)
            if extracted and ("آلبوم" in extracted or "ما مرد نیستیم" in extracted or "•" in extracted):
                text = extracted
                logger.info("wiki ok page=%s len=%s", page, len(text))
                break
        except Exception as exc:
            logger.warning("wiki fetch failed page=%s err=%s", page, exc)

    if not text:
        logger.warning("wiki unavailable; using FALLBACK_DISCOGRAPHY")
        text = FALLBACK_DISCOGRAPHY

    if len(text) > 6000:
        text = text[:6000] + "\n…"

    _cache_text = text
    _cache_at = now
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
        "album",
        "track",
        "song",
        "با موهایم",
        "با موهايم",
    )
    return any(k in p for k in keys)


def build_context_block(discography: str) -> str:
    body = (discography or "").strip() or FALLBACK_DISCOGRAPHY
    return (
        "[منبع معتبر آلبوم/ترک شاهین نجفی]\n"
        "برای نام آلبوم و ترک فقط از متن زیر استفاده کن.\n"
        "اگر موردی در این متن نبود بگو در این فهرست نیست؛ از خودت آلبوم/ترک نساز.\n"
        "اگر نام تقریبی بود، نزدیک‌ترین نام درست داخل همین متن را بگو.\n\n"
        f"{body}"
    )