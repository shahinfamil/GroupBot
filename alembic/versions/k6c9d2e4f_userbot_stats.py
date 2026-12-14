"""add historical userbot message statistics and scan state

Revision ID: k6c9d2e4f
Revises: i4b8c1d3e
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "k6c9d2e4f"
down_revision: Union[str, Sequence[str], None] = "i4b8c1d3e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_members",
        sa.Column("historical_message_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "userbot_scan_state",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("group_chat_id", sa.BigInteger(), nullable=False, unique=True),
        sa.Column("oldest_message_id", sa.Integer(), nullable=True),
        sa.Column("last_message_id", sa.Integer(), nullable=True),
        sa.Column("scan_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("userbot_scan_state")
    op.drop_column("group_members", "historical_message_count")
