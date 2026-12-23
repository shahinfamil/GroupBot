import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Awaitable, Callable

from sqlalchemy import func, select
from telethon import TelegramClient
from telethon.errors import FloodWaitError

from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal
from backend.app.models.group import Group
from backend.app.models.member import GroupMember, UserBotScanState
from backend.app.models.userbot_extraction import UserBotExtractionJob

_client: TelegramClient | None = None
_client_lock = asyncio.Lock()
_scan_lock = asyncio.Lock()
_join_date_lock = asyncio.Lock()
_extraction_task_lock = asyncio.Lock()
_extraction_tasks: dict[tuple[int, str], asyncio.Task] = {}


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


async def backfill_group_join_dates(
    chat_id: int,
    progress_callback: Callable[[int, int | None, int], Awaitable[None]] | None = None,
) -> dict:
    """Import actual participant join dates exposed by Telegram's MTProto API."""
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        return {"ok": False, "error": "TELEGRAM_API_ID و TELEGRAM_API_HASH تنظیم نشده‌اند"}

    async with _join_date_lock:
        try:
            client = await get_shared_client()
            entity = await client.get_entity(chat_id)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        # تاریخ تأسیس گروه/کانال — برای سازنده وقتی participant.date ندارد
        group_created_at = None
        try:
            date_val = getattr(entity, "date", None)
            if date_val is not None:
                if getattr(date_val, "tzinfo", None) is None:
                    date_val = date_val.replace(tzinfo=timezone.utc)
                group_created_at = date_val
        except Exception:
            group_created_at = None

        scanned = 0
        updated = 0
        total = None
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

                participants = client.iter_participants(entity, aggressive=True)
                async for participant_user in participants:
                    scanned += 1
                    total = getattr(participants, "total", None)
                    member = members_by_id.get(participant_user.id)
                    participant = getattr(participant_user, "participant", None)
                    joined_at = getattr(participant, "date", None) if participant else None
                    participant_type = type(participant).__name__ if participant else ""
                    is_creator = participant_type.endswith("Creator")

                    if joined_at is not None and getattr(joined_at, "tzinfo", None) is None:
                        joined_at = joined_at.replace(tzinfo=timezone.utc)

                    # سازنده بدون date → تاریخ تأسیس گروه
                    if joined_at is None and is_creator and group_created_at is not None:
                        joined_at = group_created_at

                    if joined_at is None:
                        if progress_callback and (scanned == 1 or scanned % 25 == 0):
                            await progress_callback(scanned, total, updated)
                        continue

                    if member is None:
                        member = GroupMember(
                            group_chat_id=chat_id,
                            user_telegram_id=participant_user.id,
                            username=getattr(participant_user, "username", None),
                            first_name=getattr(participant_user, "first_name", None),
                            last_name=getattr(participant_user, "last_name", None),
                            role=(
                                "creator"
                                if is_creator
                                else "administrator"
                                if participant_type.endswith("Admin")
                                else "member"
                            ),
                            status="active",
                            joined_at=joined_at,
                            join_date_verified=True,
                        )
                        session.add(member)
                        members_by_id[participant_user.id] = member
                        updated += 1
                        if progress_callback and (scanned == 1 or scanned % 25 == 0):
                            await progress_callback(scanned, total, updated)
                        continue

                    member.joined_at = joined_at
                    member.join_date_verified = True
                    if is_creator:
                        member.role = "creator"
                    updated += 1
                    if updated % 100 == 0:
                        await session.commit()
                    if progress_callback and (scanned == 1 or scanned % 25 == 0):
                        await progress_callback(scanned, total, updated)

                total = getattr(participants, "total", None)
                await session.flush()
                unresolved_in_db = (
                    await session.execute(
                        select(func.count(GroupMember.id)).where(
                            GroupMember.group_chat_id == chat_id,
                            GroupMember.status == "active",
                            GroupMember.join_date_verified == False,  # noqa: E712
                        )
                    )
                ).scalar_one()
                unresolved_from_telegram = max((total or scanned) - updated, 0)
                unresolved = max(unresolved_in_db, unresolved_from_telegram)
                scan_reached_reported_total = total is None or scanned >= total
                group.join_dates_imported = scan_reached_reported_total and unresolved == 0
                await session.commit()

            if progress_callback:
                await progress_callback(scanned, total, updated)

            print(
                f"[JOIN_DATE_SCAN] chat={chat_id} "
                f"{'COMPLETE' if group.join_dates_imported else 'PARTIAL'} "
                f"participants={scanned}/{total or 'unknown'} updated={updated} "
                f"unresolved={unresolved}",
                flush=True,
            )
            return {
                "ok": True,
                "complete": group.join_dates_imported,
                "scanned": scanned,
                "total": total,
                "updated": updated,
                "unresolved": unresolved,
            }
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


async def _update_extraction_job(job_id: int, **values) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(UserBotExtractionJob, job_id)
        if job is None:
            return
        for key, value in values.items():
            setattr(job, key, value)
        await session.commit()


async def process_join_date_extraction_queue() -> bool:
    """Claim and process one queued dashboard join-date extraction job."""
    async with AsyncSessionLocal() as session:
        job = (
            await session.execute(
                select(UserBotExtractionJob)
                .where(UserBotExtractionJob.status == "queued")
                .order_by(UserBotExtractionJob.created_at, UserBotExtractionJob.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
        ).scalar_one_or_none()
        if job is None:
            return False
        job.status = "running"
        job.error = None
        job.scanned = 0
        job.total = None
        job.updated_members = 0
        job.unresolved_members = 0
        await session.commit()
        job_id = job.id
        chat_id = job.group_chat_id

    try:
        if not settings.USERBOT_ENABLED:
            raise RuntimeError("یوزربات غیرفعال است؛ USERBOT_ENABLED را روشن کنید")
        if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
            raise RuntimeError("تنظیمات Telegram API کامل نیست")

        async def update_progress(scanned: int, total: int | None, updated: int) -> None:
            await _update_extraction_job(
                job_id,
                scanned=scanned,
                total=total,
                updated_members=updated,
            )

        result = await backfill_group_join_dates(chat_id, progress_callback=update_progress)
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "استخراج تاریخ عضویت ناموفق بود")
        await _update_extraction_job(
            job_id,
            status="partial" if result.get("unresolved", 0) else "completed",
            scanned=result.get("scanned", 0),
            total=result.get("total") or result.get("scanned", 0),
            updated_members=result.get("updated", 0),
            unresolved_members=result.get("unresolved", 0),
            error=None,
        )
    except Exception as exc:
        await _update_extraction_job(job_id, status="failed", error=str(exc))
    return True


async def userbot_extraction_worker() -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            UserBotExtractionJob.__table__.update()
            .where(UserBotExtractionJob.status == "running")
            .values(status="queued", error=None)
        )
        await session.commit()

    while True:
        try:
            processed = await process_join_date_extraction_queue()
            if not processed:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[USERBOT_EXTRACTION_WORKER] ERROR: {exc}", flush=True)
            await asyncio.sleep(3)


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


async def start_missing_group_extractions(chat_id: int, extraction: str = "all") -> dict:
    """Queue only unfinished extraction jobs for one group."""
    if extraction not in {"all", "history", "join_dates"}:
        return {"ok": False, "error": "نوع استخراج نامعتبر است"}
    started: list[str] = []
    running: list[str] = []
    already_done: list[str] = []

    async with _extraction_task_lock:
        async with AsyncSessionLocal() as session:
            group = (
                await session.execute(select(Group).where(Group.chat_id == chat_id))
            ).scalar_one_or_none()
            if group is None:
                return {"ok": False, "error": "گروه هنوز همگام‌سازی نشده است؛ ابتدا /sync را بزنید"}

            scan_state = (
                await session.execute(
                    select(UserBotScanState).where(UserBotScanState.group_chat_id == chat_id)
                )
            ).scalar_one_or_none()
            history_done = group.history_imported or bool(scan_state and scan_state.scan_complete)
            if history_done and not group.history_imported:
                group.history_imported = True

            pending_join_id = (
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
            join_dates_done = group.join_dates_imported and pending_join_id is None
            await session.commit()

        jobs = []
        if extraction in {"all", "history"}:
            jobs.append(("history", history_done))
        if extraction in {"all", "join_dates"}:
            jobs.append(("join_dates", join_dates_done))

        needs_client = any(
            not done
            and not (
                (task := _extraction_tasks.get((chat_id, kind)))
                and not task.done()
            )
            for kind, done in jobs
        )
        if needs_client:
            if not settings.USERBOT_ENABLED:
                return {"ok": False, "error": "یوزربات غیرفعال است؛ USERBOT_ENABLED را روشن کنید"}
            if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
                return {"ok": False, "error": "تنظیمات Telegram API کامل نیست"}
            try:
                await get_shared_client()
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

        for kind, done in jobs:
            if done:
                already_done.append(kind)
                continue

            key = (chat_id, kind)
            task = _extraction_tasks.get(key)
            if task and not task.done():
                running.append(kind)
                continue

            if kind == "history":
                coroutine = scan_group_history(chat_id, batch_size=500)
            else:
                coroutine = backfill_group_join_dates(chat_id)
            task = asyncio.create_task(coroutine)
            _extraction_tasks[key] = task

            def clear_task(completed_task: asyncio.Task, task_key: tuple[int, str] = key) -> None:
                if _extraction_tasks.get(task_key) is completed_task:
                    _extraction_tasks.pop(task_key, None)

            task.add_done_callback(clear_task)
            started.append(kind)

    return {"ok": True, "started": started, "running": running, "already_done": already_done}