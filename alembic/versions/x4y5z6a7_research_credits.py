"""research credits for AI research

Revision ID: x4y5z6a7
Revises: w3x4y5z6
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "x4y5z6a7"
down_revision: Union[str, None] = "w3x4y5z6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("research_credits_enabled", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "group_settings",
        sa.Column("research_daily_free", sa.Integer(), server_default="5", nullable=False),
    )
    op.add_column(
        "group_settings",
        sa.Column("research_points_per_credit", sa.Integer(), server_default="10", nullable=False),
    )
    op.add_column(
        "group_settings",
        sa.Column(
            "research_no_credit_message",
            sa.Text(),
            server_default=(
                "کردیت تحقیق نداری.\n"
                "سهمیه رایگان روزانه: {free_left}/{free_daily}\n"
                "کردیت خریداری‌شده: {credits}\n"
                "برای تبدیل امتیاز: تبدیل کردیت"
            ),
            nullable=False,
        ),
    )
    op.add_column(
        "group_settings",
        sa.Column(
            "research_convert_message",
            sa.Text(),
            server_default=(
                "✅ {credits} کردیت تحقیق اضافه شد.\n"
                "امتیاز کم‌شده: {points_spent}\n"
                "امتیاز باقی: {points}\n"
                "کردیت کل: {total_credits}"
            ),
            nullable=False,
        ),
    )
    op.add_column(
        "group_members",
        sa.Column("research_credits", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "research_usage",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("group_chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("free_used", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint(
            "group_chat_id", "user_telegram_id", "usage_date", name="uq_research_usage_day"
        ),
    )
    op.create_index(
        "ix_research_usage_group_user_day",
        "research_usage",
        ["group_chat_id", "user_telegram_id", "usage_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_research_usage_group_user_day", table_name="research_usage")
    op.drop_table("research_usage")
    op.drop_column("group_members", "research_credits")
    op.drop_column("group_settings", "research_convert_message")
    op.drop_column("group_settings", "research_no_credit_message")
    op.drop_column("group_settings", "research_points_per_credit")
    op.drop_column("group_settings", "research_daily_free")
    op.drop_column("group_settings", "research_credits_enabled")