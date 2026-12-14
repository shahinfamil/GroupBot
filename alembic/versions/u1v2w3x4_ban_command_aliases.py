"""support multiple ban command aliases

Revision ID: u1v2w3x4
Revises: t1u2v3w4
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "u1v2w3x4"
down_revision: Union[str, Sequence[str], None] = "t1u2v3w4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "group_settings",
        "reply_ban_command",
        existing_type=sa.String(length=50),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "group_settings",
        "reply_ban_command",
        existing_type=sa.Text(),
        type_=sa.String(length=50),
        existing_nullable=False,
    )
