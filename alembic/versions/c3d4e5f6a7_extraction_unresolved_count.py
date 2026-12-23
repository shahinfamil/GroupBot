"""track members without retrievable join dates

Revision ID: c3d4e5f6a7
Revises: b2c3d4e5f6
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7"
down_revision: Union[str, None] = "b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.add_column(
        "userbot_extraction_jobs",
        sa.Column("unresolved_members", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("userbot_extraction_jobs", "unresolved_members")