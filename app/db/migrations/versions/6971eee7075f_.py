"""empty message

Revision ID: 6971eee7075f
Revises: ceb1bf3f8ec9
Create Date: 2026-11-27 10:34:23.401874

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6971eee7075f'
down_revision: Union[str, None] = 'ceb1bf3f8ec9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
