"""Drop the permanent status from care reminders

A reminder's "done" now lives only on that day's occurrence (reminder_logs), so a daily
reminder is not marked done for every future day.

Revision ID: 6d7e8f9a0b1c
Revises: 5c6d7e8f9a0b
Create Date: 2026-11-20 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6d7e8f9a0b1c"
down_revision: Union[str, None] = "5c6d7e8f9a0b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("care_reminders", "status")


def downgrade() -> None:
    op.add_column("care_reminders", sa.Column("status", sa.String(), nullable=False, server_default="not_started"))
