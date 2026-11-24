"""merge the two migration heads (care reminder columns + reporting)

Revision ID: b1c2d3e4f5a6
Revises: a0b1c2d3e4f5, c64e3c3f668d
Create Date: 2026-11-24 13:00:00.000000

"""
from typing import Sequence, Union


revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = ("a0b1c2d3e4f5", "c64e3c3f668d")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
