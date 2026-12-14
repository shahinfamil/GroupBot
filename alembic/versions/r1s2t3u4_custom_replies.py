"""add custom keyword replies

Revision ID: r1s2t3u4
Revises: q2r3s4t5
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "r1s2t3u4"
down_revision: Union[str, Sequence[str], None] = "q2r3s4t5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("custom_replies_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("group_settings", sa.Column("custom_replies", sa.Text(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("group_settings", "custom_replies")
    op.drop_column("group_settings", "custom_replies_enabled")
