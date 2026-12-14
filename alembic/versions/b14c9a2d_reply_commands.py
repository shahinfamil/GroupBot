"""add reply moderation command settings

Revision ID: b14c9a2d
Revises: 3f7c8a1d
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b14c9a2d"
down_revision: Union[str, Sequence[str], None] = "3f7c8a1d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("reply_commands_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("group_settings", sa.Column("reply_warn_command", sa.String(length=50), nullable=False, server_default="اخطار"))
    op.add_column("group_settings", sa.Column("reply_mute_command", sa.String(length=50), nullable=False, server_default="سکوت"))
    op.add_column("group_settings", sa.Column("reply_unmute_command", sa.String(length=50), nullable=False, server_default="رفع سکوت"))
    op.add_column("group_settings", sa.Column("reply_kick_command", sa.String(length=50), nullable=False, server_default="اخراج"))
    op.add_column("group_settings", sa.Column("reply_ban_command", sa.String(length=50), nullable=False, server_default="بن"))
    op.add_column("group_settings", sa.Column("reply_ban_action", sa.String(length=20), nullable=False, server_default="ban"))


def downgrade() -> None:
    op.drop_column("group_settings", "reply_ban_action")
    op.drop_column("group_settings", "reply_ban_command")
    op.drop_column("group_settings", "reply_kick_command")
    op.drop_column("group_settings", "reply_unmute_command")
    op.drop_column("group_settings", "reply_mute_command")
    op.drop_column("group_settings", "reply_warn_command")
    op.drop_column("group_settings", "reply_commands_enabled")
