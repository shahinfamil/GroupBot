"""track verified member join dates and group backfills

Revision ID: a1b2c3d4e5
Revises: z6b7c8d9
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5"
down_revision: Union[str, None] = "z6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_members",
        sa.Column("join_date_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "groups",
        sa.Column("join_dates_imported", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("groups", "join_dates_imported")
    op.drop_column("group_members", "join_date_verified")