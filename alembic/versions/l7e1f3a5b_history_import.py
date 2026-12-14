"""add one-time historical import state to groups

Revision ID: l7e1f3a5b
Revises: k6c9d2e4f
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "l7e1f3a5b"
down_revision: Union[str, Sequence[str], None] = "k6c9d2e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("groups", sa.Column("history_imported", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("groups", sa.Column("history_imported_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "history_imported_at")
    op.drop_column("groups", "history_imported")
