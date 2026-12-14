from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.group import Group, GroupSettings


async def get_group_by_chat_id(session: AsyncSession, chat_id: int) -> Group | None:
    result = await session.execute(
        select(Group)
        .options(selectinload(Group.settings))
        .where(Group.chat_id == chat_id)
    )
    return result.scalar_one_or_none()


async def get_group_settings(session: AsyncSession, chat_id: int) -> GroupSettings | None:
    group = await get_group_by_chat_id(session, chat_id)
    if group:
        return group.settings
    return None


async def get_all_active_groups(session: AsyncSession) -> list[Group]:
    result = await session.execute(
        select(Group)
        .options(selectinload(Group.settings))
        .where(Group.is_active == True)
        .order_by(Group.created_at.desc())
    )
    return list(result.scalars().all())