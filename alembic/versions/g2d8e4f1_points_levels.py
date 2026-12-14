"""add points and levels system

Revision ID: g2d8e4f1
Revises: f7a1b2c3
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "g2d8e4f1"
down_revision: Union[str, Sequence[str], None] = "f7a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("points_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("group_settings", sa.Column("daily_points_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("group_settings", sa.Column("daily_points_phrase", sa.String(length=200), nullable=False, server_default="امتیاز روزانه"))
    op.add_column("group_settings", sa.Column("daily_points_amount", sa.Integer(), nullable=False, server_default="10"))
    op.add_column("group_settings", sa.Column("activity_points_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("group_settings", sa.Column("activity_points_amount", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("group_settings", sa.Column("activity_points_interval", sa.Integer(), nullable=False, server_default="60"))
    op.add_column("group_settings", sa.Column("level_names", sa.Text(), nullable=False, server_default="تازه‌وارد,فعال,فعال‌تر,حامی,افسانه"))
    op.add_column("group_settings", sa.Column("level_thresholds", sa.String(length=200), nullable=False, server_default="0,100,300,700,1500"))

    op.add_column("group_members", sa.Column("points", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_members", sa.Column("activity_points", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_members", sa.Column("daily_points", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_members", sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_members", sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("group_members", sa.Column("last_daily_claim", sa.Date(), nullable=True))


def downgrade() -> None:
    for column in ("last_daily_claim", "last_activity_at", "message_count", "daily_points", "activity_points", "points"):
        op.drop_column("group_members", column)
    for column in ("level_thresholds", "level_names", "activity_points_interval", "activity_points_amount", "activity_points_enabled", "daily_points_amount", "daily_points_phrase", "daily_points_enabled", "points_enabled"):
        op.drop_column("group_settings", column)
