"""Link care reminders to the chat message they were created from

Revision ID: a0b1c2d3e4f5
Revises: 9a0b1c2d3e4f
Create Date: 2026-11-22 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a0b1c2d3e4f5"
down_revision: Union[str, None] = "9a0b1c2d3e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("care_reminders", sa.Column("source_message_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_care_reminders_source_message_id", "care_reminders", "messages",
        ["source_message_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_care_reminders_source_message_id", "care_reminders", ["source_message_id"])


def downgrade() -> None:
    op.drop_index("ix_care_reminders_source_message_id", table_name="care_reminders")
    op.drop_constraint("fk_care_reminders_source_message_id", "care_reminders", type_="foreignkey")
    op.drop_column("care_reminders", "source_message_id")
