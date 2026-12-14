"""replace activity points with configurable phrase reset interval

Revision ID: h3a7b9c2d
Revises: g2d8e4f1
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "h3a7b9c2d"
down_revision: Union[str, Sequence[str], None] = "g2d8e4f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("daily_points_reset_hours", sa.Integer(), nullable=False, server_default="24"),
    )

    op.drop_column("group_settings", "activity_points_interval")
    op.drop_column("group_settings", "activity_points_amount")
    op.drop_column("group_settings", "activity_points_enabled")

    op.alter_column(
        "group_members",
        "last_daily_claim",
        existing_type=sa.Date(),
        type_=sa.DateTime(timezone=True),
        existing_nullable=True,
        postgresql_using="last_daily_claim::timestamp",
    )
    op.drop_column("group_members", "last_activity_at")
    op.drop_column("group_members", "activity_points")


def downgrade() -> None:
    op.add_column("group_members", sa.Column("activity_points", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_members", sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column(
        "group_members",
        "last_daily_claim",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.Date(),
        existing_nullable=True,
        postgresql_using="last_daily_claim::date",
    )

    op.add_column("group_settings", sa.Column("activity_points_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("group_settings", sa.Column("activity_points_amount", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("group_settings", sa.Column("activity_points_interval", sa.Integer(), nullable=False, server_default="60"))
    op.drop_column("group_settings", "daily_points_reset_hours")
