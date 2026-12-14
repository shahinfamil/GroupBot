"""add customizable unban command and message

Revision ID: t1u2v3w4
Revises: s1t2u3v4
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "t1u2v3w4"
down_revision: Union[str, Sequence[str], None] = "s1t2u3v4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("reply_unban_command", sa.String(length=50), nullable=False, server_default="رفع مسدودی"))
    op.add_column("group_settings", sa.Column("reply_unban_message", sa.Text(), nullable=False, server_default="مسدودی کاربر ({mention}) رفع شد."))


def downgrade() -> None:
    op.drop_column("group_settings", "reply_unban_message")
    op.drop_column("group_settings", "reply_unban_command")
