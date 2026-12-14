"""add group member management

Revision ID: 7a1c4d2e
Revises: 531e28de61a6
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7a1c4d2e"
down_revision: Union[str, Sequence[str], None] = "531e28de61a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_members",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=True),
        sa.Column("first_name", sa.String(length=150), nullable=True),
        sa.Column("last_name", sa.String(length=150), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("warn_count", sa.Integer(), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_chat_id", "user_telegram_id", name="uq_group_member"),
    )
    op.create_index("ix_group_members_group_chat_id", "group_members", ["group_chat_id"])
    op.create_index("ix_group_members_user_telegram_id", "group_members", ["user_telegram_id"])


def downgrade() -> None:
    op.drop_index("ix_group_members_user_telegram_id", table_name="group_members")
    op.drop_index("ix_group_members_group_chat_id", table_name="group_members")
    op.drop_table("group_members")
