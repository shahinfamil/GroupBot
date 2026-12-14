"""add warning mute and reset timestamps

Revision ID: 3f7c8a1d
Revises: 7a1c4d2e
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3f7c8a1d"
down_revision: Union[str, Sequence[str], None] = "7a1c4d2e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_members", sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("group_members", sa.Column("warn_reset_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("group_members", "warn_reset_at")
    op.drop_column("group_members", "muted_until")
