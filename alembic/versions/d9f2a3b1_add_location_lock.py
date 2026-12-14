"""add location lock setting

Revision ID: d9f2a3b1
Revises: c8e2f4a1
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d9f2a3b1"
down_revision: Union[str, Sequence[str], None] = "c8e2f4a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("lock_locations", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "lock_locations")
