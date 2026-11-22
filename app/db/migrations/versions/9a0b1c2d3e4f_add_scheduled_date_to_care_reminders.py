"""Add scheduled_date to care reminders (one-time reminders on a specific date)

Revision ID: 9a0b1c2d3e4f
Revises: 8f9a0b1c2d3e
Create Date: 2026-11-22 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9a0b1c2d3e4f"
down_revision: Union[str, None] = "8f9a0b1c2d3e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("care_reminders", sa.Column("scheduled_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("care_reminders", "scheduled_date")
