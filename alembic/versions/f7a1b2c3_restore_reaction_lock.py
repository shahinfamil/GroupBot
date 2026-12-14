"""restore reaction lock setting

Revision ID: f7a1b2c3
Revises: e4b6c2d1
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f7a1b2c3"
down_revision: Union[str, Sequence[str], None] = "e4b6c2d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("lock_reactions", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "lock_reactions")
