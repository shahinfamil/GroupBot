"""add customizable reply moderation messages

Revision ID: d3e6f1a2
Revises: b14c9a2d
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d3e6f1a2"
down_revision: Union[str, Sequence[str], None] = "b14c9a2d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("reply_warn_message", sa.Text(), nullable=False, server_default="کاربر ({mention}) اخطار دریافت کرد. اخطار: {warn_count}/{warn_limit}"))
    op.add_column("group_settings", sa.Column("reply_mute_message", sa.Text(), nullable=False, server_default="کاربر ({mention}) سکوت شد."))
    op.add_column("group_settings", sa.Column("reply_unmute_message", sa.Text(), nullable=False, server_default="سکوت کاربر ({mention}) رفع شد."))
    op.add_column("group_settings", sa.Column("reply_kick_message", sa.Text(), nullable=False, server_default="کاربر ({mention}) از گروه اخراج شد."))
    op.add_column("group_settings", sa.Column("reply_ban_message", sa.Text(), nullable=False, server_default="کاربر ({mention}) از گروه مسدود شد."))


def downgrade() -> None:
    op.drop_column("group_settings", "reply_ban_message")
    op.drop_column("group_settings", "reply_kick_message")
    op.drop_column("group_settings", "reply_unmute_message")
    op.drop_column("group_settings", "reply_mute_message")
    op.drop_column("group_settings", "reply_warn_message")
