"""add antiflood mute message setting

Revision ID: p1q2r3s4
Revises: o1p2q3r4
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "p1q2r3s4"
down_revision: Union[str, Sequence[str], None] = "o1p2q3r4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column(
            "antiflood_mute_message",
            sa.Text(),
            nullable=False,
            server_default="کاربر ({mention}) به‌خاطر تکرار پیام‌ها به مدت {duration} سکوت شد.",
        ),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "antiflood_mute_message")
