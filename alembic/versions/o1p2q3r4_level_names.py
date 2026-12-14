"""update level names and combined thresholds

Revision ID: o1p2q3r4
Revises: n9a3b5c7d
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op

revision: str = "o1p2q3r4"
down_revision: Union[str, Sequence[str], None] = "n9a3b5c7d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE group_settings SET level_names = 'تازه وارد,اشرار,شر اعظم,تابو شکن,عاصی,رادیکال,فامیل,ساواکی'")
    op.execute("UPDATE group_settings SET level_thresholds = '0,125,250,375,500,625,750,1000'")


def downgrade() -> None:
    op.execute("UPDATE group_settings SET level_names = 'تازه‌وارد,فعال,فعال‌تر,حامی,افسانه'")
    op.execute("UPDATE group_settings SET level_thresholds = '0,100,300,700,1500'")
