"""merge heads

Revision ID: 93705686de40
Revises: 53cbaad39b41, 8f9a0b1c2d3e
Create Date: 2026-11-21 10:03:27.644322

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '93705686de40'
down_revision: Union[str, None] = ('53cbaad39b41', '8f9a0b1c2d3e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
