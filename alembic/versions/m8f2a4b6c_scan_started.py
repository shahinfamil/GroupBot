"""add history scan start timestamp

Revision ID: m8f2a4b6c
Revises: l7e1f3a5b
Create Date: 2026-12-07
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "m8f2a4b6c"
down_revision: Union[str, Sequence[str], None] = "l7e1f3a5b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("groups", sa.Column("history_scan_started_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "history_scan_started_at")
