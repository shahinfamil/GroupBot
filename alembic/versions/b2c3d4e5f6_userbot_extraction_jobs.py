"""add userbot extraction job queue and progress

Revision ID: b2c3d4e5f6
Revises: a1b2c3d4e5
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6"
down_revision: Union[str, None] = "a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "userbot_extraction_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_chat_id", sa.BigInteger(), nullable=False),
        sa.Column("extraction_type", sa.String(length=30), server_default="join_dates", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("scanned", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column("updated_members", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_chat_id", "extraction_type", name="uq_userbot_extraction_group_type"),
    )
    op.create_index(
        "ix_userbot_extraction_jobs_group_chat_id",
        "userbot_extraction_jobs",
        ["group_chat_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_userbot_extraction_jobs_group_chat_id", table_name="userbot_extraction_jobs")
    op.drop_table("userbot_extraction_jobs")