from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class UserBotExtractionJob(Base):
    __tablename__ = "userbot_extraction_jobs"
    __table_args__ = (
        UniqueConstraint("group_chat_id", "extraction_type", name="uq_userbot_extraction_group_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_chat_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    extraction_type: Mapped[str] = mapped_column(String(30), default="join_dates", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_members: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unresolved_members: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
