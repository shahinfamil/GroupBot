"""configure admins allowed to adjust points

Revision ID: z6b7c8d9
Revises: y5z6a7b8
Create Date: 2026-12-21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "z6b7c8d9"
down_revision: Union[str, None] = "y5z6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column("manual_points_admin_ids", sa.Text(), server_default="[]", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "manual_points_admin_ids")