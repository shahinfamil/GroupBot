import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import PeerUser, User as TlUser

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember, UserBotScanState

logger = logging.getLogger(__name__)

_client: TelegramClient | None = None
_client_lock = asyncio.Lock()
_scan_lock = asyncio.Lock()


async def get_shared_client() -> TelegramClient:
    """یک client مشترک برای listener و اسکن تاریخچه."""
    global _client

    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        raise RuntimeError("TELEGRAM_API_ID و TELEGRAM_API_HASH تنظیم نشده‌اند")

    async with _client_lock:
        if _client is not None:
            if not _client.is_connected():
                await _client.connect()
            return _client

        client = TelegramClient(
            settings.USERBOT_SESSION_NAME,
            settings.TELEGRAM_API_ID,
            settings.TELEGRAM_API_HASH,
            connection_retries=3,
            retry_delay=1,
            timeout=15,
        )
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            raise RuntimeError("یوزربات وارد نشده است؛ ابتدا login را اجرا کنید")

        await client.get_dialogs(limit=None)
        _client = client
        return _client


def _message_sender_id(message) -> int | None:
    """استخراج user_id فرستنده از پیام (همه اعضا، نه فقط یک نفر)."""
    if getattr(message, "action", None) is not None:
        return None

    sender = getattr(message, "sender", None)
    if sender is not None and isinstance(sender, TlUser) and getattr(sender, "bot", False):
        return None

    from_id = getattr(message, "from_id", None)
    if isinstance(from_id, PeerUser):
        return int(from_id.user_id)

    sender_id = getattr(message, "sender_id", None)
    if sender_id:
        try:
            return int(sender_id)
        except (TypeError, ValueError):
            return None
    return None


async def _get_or_create_member(session, chat_id: int, user_id: int) -> GroupMember | None:
    result = await session.execute(
        select(GroupMember).where(
            GroupMember.group_chat_id == chat_id,
            GroupMember.user_telegram_id == user_id,
        )
    )
    member = result.scalar_one_or_none()
    if member:
        return member

    member = GroupMember(
        group_chat_id=chat_id,
        user_telegram_id=user_id,
        role="member",
        status="active",
        historical_message_count=0,
        message_count=0,
    )
    session.add(member)
    try:
        await session.flush()
        return member
    except IntegrityError:
        await session.rollback()
        result = await session.execute(
            select(GroupMember).where(
                GroupMember.group_chat_id == chat_id,
                GroupMember.user_telegram_id == user_id,
            )
        )
        return result.scalar_one_or_none()


async def scan_group_history(chat_id: int, batch_size: int = 300) -> dict:
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return {"ok": False, "error": "TELEGRAM_API_ID و TELEGRAM_API_HASH تنظیم نشده‌اند"}

    async with _scan_lock:
        try:
            client = await get_shared_client()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        async with AsyncSessionLocal() as session:
            state = (
                await session.execute(
                    select(UserBotScanState).where(UserBotScanState.group_chat_id == chat_id)
                )
            ).scalar_one_or_none()
            if not state:
                state = UserBotScanState(group_chat_id=chat_id)
                session.add(state)
                await session.flush()

            if state.scan_complete:
                group = (
                    await session.execute(select(Group).where(Group.chat_id == chat_id))
                ).scalar_one_or_none()
                if group:
                    group.history_imported = True
                    await session.commit()
                return {"ok": True, "complete": True, "scanned": 0}

            total_scanned = 0
            offset_id = state.oldest_message_id or 0

            while True:
                batch_counts: dict[int, int] = defaultdict(int)
                batch_min_id = None
                batch_len = 0

                try:
                    kwargs = {"limit": batch_size}
                    if offset_id:
                        kwargs["offset_id"] = offset_id

                    async for message in client.iter_messages(chat_id, **kwargs):
                        batch_len += 1
                        batch_min_id = (
                            message.id if batch_min_id is None else min(batch_min_id, message.id)
                        )
                        sender_id = _message_sender_id(message)
                        if sender_id:
                            batch_counts[sender_id] += 1

                except FloodWaitError as exc:
                    wait_for = int(getattr(exc, "seconds", 5)) + 1
                    logger.warning("FloodWait %ss on history scan chat=%s", wait_for, chat_id)
                    await asyncio.sleep(wait_for)
                    continue
                except Exception as exc:
                    logger.exception("history scan batch failed chat=%s", chat_id)
                    return {"ok": False, "error": str(exc), "scanned": total_scanned}

                if batch_len == 0:
                    state.scan_complete = True
                    group = (
                        await session.execute(select(Group).where(Group.chat_id == chat_id))
                    ).scalar_one_or_none()
                    if group:
                        group.history_imported = True
                        group.history_imported_at = datetime.now(timezone.utc)
                    await session.commit()
                    print(
                        f"[HISTORY_SCAN] chat={chat_id} COMPLETE scanned≈{total_scanned}",
                        flush=True,
                    )
                    return {"ok": True, "complete": True, "scanned": total_scanned}

                # state ممکن است بعد از rollback قبلی detached باشد
                state = (
                    await session.execute(
                        select(UserBotScanState).where(UserBotScanState.group_chat_id == chat_id)
                    )
                ).scalar_one_or_none()
                if not state:
                    state = UserBotScanState(group_chat_id=chat_id)
                    session.add(state)
                    await session.flush()

                unique_users = 0
                for user_id, count in batch_counts.items():
                    member = await _get_or_create_member(session, chat_id, user_id)
                    if not member:
                        continue
                    member.historical_message_count = (
                        member.historical_message_count or 0
                    ) + count
                    unique_users += 1

                offset_id = batch_min_id
                state.oldest_message_id = batch_min_id
                total_scanned += sum(batch_counts.values())
                await session.commit()
                print(
                    f"[HISTORY_SCAN] chat={chat_id} scanned≈{total_scanned} "
                    f"users_in_batch={unique_users} offset={offset_id}",
                    flush=True,
                )
                await asyncio.sleep(0.5)


async def scan_all_active_groups(batch_size: int = 500) -> list[dict]:
    async with AsyncSessionLocal() as session:
        groups = list(
            (
                await session.execute(
                    select(Group).where(
                        Group.is_active == True,  # noqa: E712
                        Group.history_imported == False,  # noqa: E712
                    )
                )
            )
            .scalars()
            .all()
        )

    results = []
    for group in groups:
        try:
            result = await scan_group_history(group.chat_id, batch_size)
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}
        results.append({"chat_id": group.chat_id, **result})
    return results