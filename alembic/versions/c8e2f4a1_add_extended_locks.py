"""add reaction, poll, and full group locks

Revision ID: c8e2f4a1
Revises: a5c9d7e2
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c8e2f4a1"
down_revision: Union[str, Sequence[str], None] = "a5c9d7e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LOCK_COLUMNS = (
    "lock_reactions",
    "lock_polls",
    "lock_all",
)


def upgrade() -> None:
    for column in LOCK_COLUMNS:
        op.add_column(
            "group_settings",
            sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    for column in reversed(LOCK_COLUMNS):
        op.drop_column("group_settings", column)
