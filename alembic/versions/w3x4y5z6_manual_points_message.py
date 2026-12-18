"""add manual points feedback message

Revision ID: w3x4y5z6
Revises: v2w3x4y5
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "w3x4y5z6"
down_revision: Union[str, Sequence[str], None] = "v2w3x4y5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column(
            "manual_points_message",
            sa.Text(),
            nullable=False,
            server_default="✅ {amount} امتیاز {action} برای {name}.\nامتیاز فعلی: {points}",
        ),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "manual_points_message")
