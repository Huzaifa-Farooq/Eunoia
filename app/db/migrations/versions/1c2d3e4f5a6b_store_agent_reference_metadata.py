"""Store agent reference metadata on messages

Revision ID: 1c2d3e4f5a6b
Revises: 9f4b1c7a6d3e
Create Date: 2026-04-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "1c2d3e4f5a6b"
down_revision: Union[str, None] = "9f4b1c7a6d3e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("referenced_user_message_ids", sa.JSON(), nullable=True))
    op.add_column("messages", sa.Column("retrieval_diagnostics", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "retrieval_diagnostics")
    op.drop_column("messages", "referenced_user_message_ids")