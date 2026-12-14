"""add phrase reward list and custom reward message

Revision ID: i4b8c1d3e
Revises: h3a7b9c2d
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "i4b8c1d3e"
down_revision: Union[str, Sequence[str], None] = "h3a7b9c2d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("daily_points_phrases", sa.Text(), nullable=False, server_default="امتیاز روزانه|10"),
    )
    op.add_column(
        "group_settings",
        sa.Column(
            "daily_points_reward_message",
            sa.Text(),
            nullable=False,
            server_default="🎯 شما {amount} امتیاز گرفتید! امتیاز کل: {points}",
        ),
    )
    op.add_column(
        "group_members",
        sa.Column("daily_phrase_claims", sa.Text(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "daily_points_reward_message")
    op.drop_column("group_settings", "daily_points_phrases")
    op.drop_column("group_members", "daily_phrase_claims")
