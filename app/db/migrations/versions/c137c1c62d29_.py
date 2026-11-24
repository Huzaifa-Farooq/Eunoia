"""empty message

Revision ID: c137c1c62d29
Revises: a0b1c2d3e4f5, c64e3c3f668d
Create Date: 2026-11-23 13:02:16.855426

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c137c1c62d29'
down_revision: Union[str, None] = ('a0b1c2d3e4f5', 'c64e3c3f668d')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
