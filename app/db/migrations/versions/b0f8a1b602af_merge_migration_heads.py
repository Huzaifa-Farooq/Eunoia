"""merge migration heads

Revision ID: b0f8a1b602af
Revises: 5c6d7e8f9a0b, 88f46966ce89
Create Date: 2026-11-19 23:13:33.640942

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b0f8a1b602af'
down_revision: Union[str, None] = ('5c6d7e8f9a0b', '88f46966ce89')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
