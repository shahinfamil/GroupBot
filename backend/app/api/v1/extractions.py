from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import require_admin
from backend.app.core.config import settings
from backend.app.db.session import get_db
from backend.app.models.group import Group
from backend.app.models.userbot_extraction import UserBotExtractionJob

router = APIRouter(prefix="/groups", tags=["Userbot Extractions"])


def serialize_job(job: UserBotExtractionJob | None, *, already_complete: bool = False) -> dict:
    if already_complete:
        return {
            "status": "completed",
            "progress": 100,
            "scanned": job.scanned if job else 0,
            "total": job.total if job else None,
            "updated_members": job.updated_members if job else 0,
            "error": None,
        }
    if job is None:
        return {
            "status": "idle",
            "progress": 0,
            "scanned": 0,
            "total": None,
            "updated_members": 0,
            "error": None,
        }
    progress = 0
    if job.status == "completed":
        progress = 100
    elif job.total and job.total > 0:
        progress = min(99, int(job.scanned * 100 / job.total))
    return {
        "status": job.status,
        "progress": progress,
        "scanned": job.scanned,
        "total": job.total,
        "updated_members": job.updated_members,
        "error": job.error,
    }


@router.get("/{chat_id}/join-date-extraction")
async def get_join_date_extraction_status(
    chat_id: int,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    group = (await db.execute(select(Group).where(Group.chat_id == chat_id))).scalar_one_or_none()
    if group is None:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد")
    job = (
        await db.execute(
            select(UserBotExtractionJob).where(
                UserBotExtractionJob.group_chat_id == chat_id,
                UserBotExtractionJob.extraction_type == "join_dates",
            )
        )
    ).scalar_one_or_none()
    already_complete = group.join_dates_imported and not (
        job and job.status in {"queued", "running"}
    )
    return serialize_job(job, already_complete=already_complete)


@router.post("/{chat_id}/join-date-extraction")
async def start_join_date_extraction(
    chat_id: int,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
):
    group = (await db.execute(select(Group).where(Group.chat_id == chat_id))).scalar_one_or_none()
    if group is None:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد؛ ابتدا آن را با دستور /sync همگام کنید")

    job = (
        await db.execute(
            select(UserBotExtractionJob).where(
                UserBotExtractionJob.group_chat_id == chat_id,
                UserBotExtractionJob.extraction_type == "join_dates",
            )
        )
    ).scalar_one_or_none()
    if job and job.status in {"queued", "running"}:
        return serialize_job(job)
    if group.join_dates_imported:
        return serialize_job(job, already_complete=True)
    if not settings.USERBOT_ENABLED:
        raise HTTPException(status_code=503, detail="یوزربات غیرفعال است؛ USERBOT_ENABLED را روشن کنید")
    if not settings.TELEGRAM_API_ID or not settings.TELEGRAM_API_HASH:
        raise HTTPException(status_code=503, detail="تنظیمات Telegram API کامل نیست")

    if job is None:
        job = UserBotExtractionJob(group_chat_id=chat_id, extraction_type="join_dates")
        db.add(job)
    else:
        job.status = "queued"
        job.scanned = 0
        job.total = None
        job.updated_members = 0
        job.error = None

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        job = (
            await db.execute(
                select(UserBotExtractionJob).where(
                    UserBotExtractionJob.group_chat_id == chat_id,
                    UserBotExtractionJob.extraction_type == "join_dates",
                )
            )
        ).scalar_one_or_none()
        if job is None:
            raise HTTPException(status_code=409, detail="ایجاد درخواست استخراج ناموفق بود")
    else:
        await db.refresh(job)

    return serialize_job(job)
