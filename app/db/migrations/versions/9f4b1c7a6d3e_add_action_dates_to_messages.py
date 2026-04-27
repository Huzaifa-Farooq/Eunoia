"""Add action date fields to messages

Revision ID: 9f4b1c7a6d3e
Revises: 7a1c9d2e4b6f
Create Date: 2026-04-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9f4b1c7a6d3e"
down_revision: Union[str, None] = "7a1c9d2e4b6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("action_date_start", sa.DateTime(), nullable=True))
    op.add_column("messages", sa.Column("action_date_end", sa.DateTime(), nullable=True))
    op.add_column("messages", sa.Column("action_date_source", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "action_date_source")
    op.drop_column("messages", "action_date_end")
    op.drop_column("messages", "action_date_start")
