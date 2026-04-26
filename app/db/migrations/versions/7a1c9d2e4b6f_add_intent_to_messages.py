"""Add intent column to messages

Revision ID: 7a1c9d2e4b6f
Revises: 3e7f5a2b1c4d
Create Date: 2026-04-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7a1c9d2e4b6f"
down_revision: Union[str, None] = "3e7f5a2b1c4d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("intent", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "intent")
