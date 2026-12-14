"""remove reaction lock setting

Revision ID: e4b6c2d1
Revises: d9f2a3b1
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e4b6c2d1"
down_revision: Union[str, Sequence[str], None] = "d9f2a3b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("group_settings", "lock_reactions")


def downgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("lock_reactions", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
