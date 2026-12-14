"""add member telegram custom title tag

Revision ID: s1t2u3v4
Revises: r1s2t3u4
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "s1t2u3v4"
down_revision: Union[str, Sequence[str], None] = "r1s2t3u4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("group_members", sa.Column("member_tag", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("group_members", "member_tag")
