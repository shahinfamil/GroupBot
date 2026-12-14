"""add customizable pardon warning message

Revision ID: a5c9d7e2
Revises: d3e6f1a2
Create Date: 2026-12-04
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a5c9d7e2"
down_revision: Union[str, Sequence[str], None] = "d3e6f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_settings",
        sa.Column(
            "reply_pardon_message",
            sa.Text(),
            nullable=False,
            server_default="کاربر ({mention}) بخشیده شد و اخطارها صفر شد.",
        ),
    )


def downgrade() -> None:
    op.drop_column("group_settings", "reply_pardon_message")
