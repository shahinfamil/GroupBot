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


async def scan_group_history(chat_id: int, batch_size: int = 300) -> dict:
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return {"ok": False, "error": "TELEGRAM_API_ID و TELEGRAM_API_HASH تنظیم نشده‌اند"}

    client = TelegramClient(
        settings.USERBOT_SESSION_NAME,
        settings.TELEGRAM_API_ID,
        settings.TELEGRAM_API_HASH,
    )

    try:
        await client.connect()
        if not await client.is_user_authorized():
            return {"ok": False, "error": "یوزربات وارد نشده است؛ ابتدا login.py را اجرا کنید"}

        await client.get_dialogs(limit=None)

        async with AsyncSessionLocal() as session:
            state = (await session.execute(
                select(UserBotScanState).where(UserBotScanState.group_chat_id == chat_id)
            )).scalar_one_or_none()
            if not state:
                state = UserBotScanState(group_chat_id=chat_id)
                session.add(state)
                await session.flush()

            if state.scan_complete:
                group = (await session.execute(select(Group).where(Group.chat_id == chat_id))).scalar_one_or_none()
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
                        batch_min_id = message.id if batch_min_id is None else min(batch_min_id, message.id)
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
                    group = (await session.execute(select(Group).where(Group.chat_id == chat_id))).scalar_one_or_none()
                    if group:
                        group.history_imported = True
                        group.history_imported_at = datetime.now(timezone.utc)
                    await session.commit()
                    return {"ok": True, "complete": True, "scanned": total_scanned}

                for user_id, count in batch_counts.items():
                    member = (await session.execute(
                        select(GroupMember).where(
                            GroupMember.group_chat_id == chat_id,
                            GroupMember.user_telegram_id == user_id,
                        )
                    )).scalar_one_or_none()
                    if not member:
                        member = GroupMember(
                            group_chat_id=chat_id,
                            user_telegram_id=user_id,
                            role="member",
                            status="active",
                            historical_message_count=0,
                            message_count=0,
                        )
                        session.add(member)
                        await session.flush()
                    member.historical_message_count = (member.historical_message_count or 0) + count

                offset_id = batch_min_id
                state.oldest_message_id = batch_min_id
                total_scanned += sum(batch_counts.values())
                await session.commit()
                print(f"[HISTORY_SCAN] chat={chat_id} scanned≈{total_scanned} offset={offset_id}", flush=True)
                await asyncio.sleep(0.5)

    finally:
        await client.disconnect()


async def scan_all_active_groups(batch_size: int = 500) -> list[dict]:
    async with AsyncSessionLocal() as session:
        groups = list((await session.execute(
            select(Group).where(
                Group.is_active == True,
                Group.history_imported == False,
            )
        )).scalars().all())

    results = []
    for group in groups:
        try:
            result = await scan_group_history(group.chat_id, batch_size)
        except ValueError as exc:
            result = {"ok": False, "error": str(exc)}
        results.append({"chat_id": group.chat_id, **result})
    return results
