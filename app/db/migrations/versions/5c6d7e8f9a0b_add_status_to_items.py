"""Add status to messages and care reminders

Revision ID: 5c6d7e8f9a0b
Revises: 4b8d2e6f1a9c
Create Date: 2026-11-18 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5c6d7e8f9a0b"
down_revision: Union[str, None] = "4b8d2e6f1a9c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("status", sa.Text(), nullable=False, server_default="not_started"))
    op.add_column("care_reminders", sa.Column("status", sa.String(), nullable=False, server_default="not_started"))


def downgrade() -> None:
    op.drop_column("care_reminders", "status")
    op.drop_column("messages", "status")
