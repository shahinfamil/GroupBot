from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aiogram.types import User

from backend.app.models.member import GroupMember


async def upsert_group_member(session: AsyncSession, chat_id: int, user: User, role: str = "member", status: str = "active"):
    if user.is_bot:
        return None

    result = await session.execute(
        select(GroupMember).where(
            GroupMember.group_chat_id == chat_id,
            GroupMember.user_telegram_id == user.id,
        )
    )
    member = result.scalar_one_or_none()

    stored_name = str(getattr(user, "first_name", "") or "").strip().lower()
    is_deleted = bool(getattr(user, "is_deleted", False)) or stored_name in {"deleted account", "deletedaccount", "deleted user", "حساب حذف‌شده", "حساب حذف شده"}
    effective_status = "left" if is_deleted else status

    if member:
        member.username = user.username
        member.first_name = user.first_name
        member.last_name = user.last_name
        member.role = role
        if effective_status:
            member.status = effective_status
    else:
        member = GroupMember(
            group_chat_id=chat_id,
            user_telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            role=role,
            status=effective_status,
        )
        session.add(member)

    await session.commit()
    return member
