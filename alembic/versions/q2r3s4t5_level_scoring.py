"""add configurable level scoring settings

Revision ID: q2r3s4t5
Revises: p1q2r3s4
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "q2r3s4t5"
down_revision: Union[str, Sequence[str], None] = "p1q2r3s4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_settings", sa.Column("level_max_score", sa.Integer(), nullable=False, server_default="1000"))
    op.add_column("group_settings", sa.Column("level_points_cap", sa.Integer(), nullable=False, server_default="1000"))
    op.add_column("group_settings", sa.Column("level_messages_cap", sa.Integer(), nullable=False, server_default="50000"))
    op.add_column("group_settings", sa.Column("level_points_weight", sa.Integer(), nullable=False, server_default="50"))


def downgrade() -> None:
    op.drop_column("group_settings", "level_points_weight")
    op.drop_column("group_settings", "level_messages_cap")
    op.drop_column("group_settings", "level_points_cap")
    op.drop_column("group_settings", "level_max_score")
