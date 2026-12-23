import asyncio
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from telethon import TelegramClient
from telethon.errors import FloodWaitError

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember, UserBotScanState

_client: TelegramClient | None = None
_client_lock = asyncio.Lock()
_scan_lock = asyncio.Lock()
_join_date_lock = asyncio.Lock()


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
        )
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            raise RuntimeError("یوزربات وارد نشده است؛ ابتدا login را اجرا کنید")

        await client.get_dialogs(limit=None)
        _client = client
        return _client


async def _fetch_profile(client: TelegramClient, user_id: int) -> tuple[str | None, str | None, str | None]:
    try:
        entity = await client.get_entity(user_id)
        return (
            getattr(entity, "first_name", None),
            getattr(entity, "last_name", None),
            getattr(entity, "username", None),
        )
    except Exception:
        return None, None, None


async def backfill_group_join_dates(chat_id: int) -> dict:
    """Import actual participant join dates exposed by Telegram's MTProto API."""
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return {"ok": False, "error": "TELEGRAM_API_ID و TELEGRAM_API_HASH تنظیم نشده‌اند"}

    async with _join_date_lock:
        try:
            client = await get_shared_client()
            entity = await client.get_entity(chat_id)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        scanned = 0
        updated = 0
        try:
            async with AsyncSessionLocal() as session:
                group = (
                    await session.execute(select(Group).where(Group.chat_id == chat_id))
                ).scalar_one_or_none()
                if group is None:
                    return {"ok": False, "error": "گروه در پایگاه داده پیدا نشد"}
                if group.join_dates_imported:
                    pending_member_id = (
                        await session.execute(
                            select(GroupMember.id)
                            .where(
                                GroupMember.group_chat_id == chat_id,
                                GroupMember.status == "active",
                                GroupMember.join_date_verified == False,  # noqa: E712
                            )
                            .limit(1)
                        )
                    ).scalar_one_or_none()
                    if pending_member_id is None:
                        return {"ok": True, "complete": True, "skipped": True, "updated": 0}

                members = (
                    await session.execute(
                        select(GroupMember).where(GroupMember.group_chat_id == chat_id)
                    )
                ).scalars().all()
                members_by_id = {member.user_telegram_id: member for member in members}

                async for participant_user in client.iter_participants(entity):
                    scanned += 1
                    member = members_by_id.get(participant_user.id)
                    participant = getattr(participant_user, "participant", None)
                    joined_at = getattr(participant, "date", None)
                    if member is None or joined_at is None:
                        continue

                    member.joined_at = joined_at
                    member.join_date_verified = True
                    updated += 1
                    if updated % 100 == 0:
                        await session.commit()

                group.join_dates_imported = True
                await session.commit()

            print(
                f"[JOIN_DATE_SCAN] chat={chat_id} COMPLETE participants={scanned} updated={updated}",
                flush=True,
            )
            return {"ok": True, "complete": True, "scanned": scanned, "updated": updated}
        except Exception as exc:
            print(f"[JOIN_DATE_SCAN] chat={chat_id} FAILED: {exc}", flush=True)
            return {"ok": False, "error": str(exc), "scanned": scanned, "updated": updated}


async def backfill_all_active_group_join_dates() -> list[dict]:
    async with AsyncSessionLocal() as session:
        chat_ids = list(
            (
                await session.execute(
                    select(Group.chat_id).where(
                        Group.is_active == True,  # noqa: E712
                    )
                )
            )
            .scalars()
            .all()
        )

    results = []
    for chat_id in chat_ids:
        results.append({"chat_id": chat_id, **await backfill_group_join_dates(chat_id)})
    return results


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
                        if getattr(message, "action", None) is not None:
                            continue
                        sender_id = getattr(message, "sender_id", None)
                        if not sender_id:
                            continue
                        sender = getattr(message, "sender", None)
                        if sender is not None and getattr(sender, "bot", False):
                            continue
                        batch_counts[sender_id] += 1

                except FloodWaitError as exc:
                    await asyncio.sleep(exc.seconds + 1)
                    continue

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

                for user_id, count in batch_counts.items():
                    member = (
                        await session.execute(
                            select(GroupMember).where(
                                GroupMember.group_chat_id == chat_id,
                                GroupMember.user_telegram_id == user_id,
                            )
                        )
                    ).scalar_one_or_none()

                    need_profile = (
                        member is None
                        or not member.first_name
                        or not member.username
                    )
                    first_name = last_name = username = None
                    if need_profile:
                        first_name, last_name, username = await _fetch_profile(client, user_id)

                    if not member:
                        member = GroupMember(
                            group_chat_id=chat_id,
                            user_telegram_id=user_id,
                            first_name=first_name,
                            last_name=last_name,
                            username=username,
                            role="member",
                            status="active",
                            historical_message_count=0,
                            message_count=0,
                        )
                        session.add(member)
                        await session.flush()
                    else:
                        if not member.first_name and first_name:
                            member.first_name = first_name
                        if not member.last_name and last_name:
                            member.last_name = last_name
                        if not member.username and username:
                            member.username = username

                    member.historical_message_count = (
                        member.historical_message_count or 0
                    ) + count

                offset_id = batch_min_id
                state.oldest_message_id = batch_min_id
                total_scanned += sum(batch_counts.values())
                await session.commit()
                print(
                    f"[HISTORY_SCAN] chat={chat_id} scanned≈{total_scanned} "
                    f"users={len(batch_counts)} offset={offset_id}",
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