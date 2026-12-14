"""empty message

Revision ID: ceb1bf3f8ec9
Revises: b1c2d3e4f5a6, bff35ad68887
Create Date: 2026-11-27 09:48:49.453827

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ceb1bf3f8ec9'
down_revision: Union[str, None] = ('b1c2d3e4f5a6', 'bff35ad68887')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
