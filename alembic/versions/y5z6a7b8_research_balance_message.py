"""research balance message

Revision ID: y5z6a7b8
Revises: x4y5z6a7
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "y5z6a7b8"
down_revision: Union[str, None] = "x4y5z6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column(
            "research_balance_message",
            sa.Text(),
            server_default=(
                "📊 وضعیت کردیت تحقیق\n"
                "🆓 رایگان امروز: {free_left}/{free_daily}\n"
                "💳 کردیت خریداری‌شده: {credits}\n"
                "✨ قابل استفاده: {total}\n"
                "💱 هر کردیت = {points_per_credit} امتیاز\n"
                "تبدیل: تبدیل کردیت یا تبدیل کردیت 3"
            ),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "research_balance_message")