"""add customizable statistics response templates

Revision ID: n9a3b5c7d
Revises: m8f2a4b6c
Create Date: 2026-12-07
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "n9a3b5c7d"
down_revision: Union[str, Sequence[str], None] = "m8f2a4b6c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("personal_stats_template", sa.Text(), nullable=False, server_default="📊 آمار شما\n💬 پیام‌ها: {message_count}\n🏅 امتیازها: {points}\n🏆 سطح: {level}"))
    op.add_column("group_settings", sa.Column("points_leaderboard_template", sa.Text(), nullable=False, server_default="🏆 ده نفر برتر امتیاز\n{leaderboard}"))
    op.add_column("group_settings", sa.Column("group_leaderboard_template", sa.Text(), nullable=False, server_default="📊 ده نفر پرپیام گروه\n{leaderboard}"))


def downgrade() -> None:
    op.drop_column("group_settings", "group_leaderboard_template")
    op.drop_column("group_settings", "points_leaderboard_template")
    op.drop_column("group_settings", "personal_stats_template")
