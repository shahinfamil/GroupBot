"""add custom reply prefix matching option

Revision ID: v2w3x4y5
Revises: u1v2w3x4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "v2w3x4y5"
down_revision: Union[str, Sequence[str], None] = "u1v2w3x4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column(
            "custom_replies_prefix_match",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "custom_replies_prefix_match")
