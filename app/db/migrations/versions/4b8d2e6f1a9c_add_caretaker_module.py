"""Add caretaker module: user roles, care links, link codes, reminders, alerts

Revision ID: 4b8d2e6f1a9c
Revises: 2a3b4c5d6e7f
Create Date: 2026-11-07 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "4b8d2e6f1a9c"
down_revision: Union[str, None] = "2a3b4c5d6e7f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


user_role = postgresql.ENUM("USER", "CARETAKER", "PATIENT", name="userrole", create_type=False)
care_link_status = postgresql.ENUM("ACTIVE", "REMOVED", name="carelinkstatus", create_type=False)
link_code_purpose = postgresql.ENUM("LINK_CARETAKER", "JOIN_DEVICE", name="linkcodepurpose", create_type=False)
reminder_log_status = postgresql.ENUM("TAKEN", "SNOOZED", "MISSED", name="reminderlogstatus", create_type=False)
care_alert_type = postgresql.ENUM("MISSED_REMINDER", "HELP_REQUESTED", name="carealerttype", create_type=False)

ENUMS = [user_role, care_link_status, link_code_purpose, reminder_log_status, care_alert_type]


def upgrade() -> None:
    # Older databases were set up without this; the embeddings table needs it.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    bind = op.get_bind()
    for enum in ENUMS:
        enum.create(bind, checkfirst=True)

    op.add_column("users", sa.Column("role", user_role, nullable=False, server_default="USER"))

    op.add_column(
        "messages",
        sa.Column("added_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )

    op.create_table(
        "care_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("caretaker_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relationship_type", sa.String(), nullable=True),
        sa.Column("status", care_link_status, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_care_links_caretaker_id", "care_links", ["caretaker_id"])
    op.create_index("ix_care_links_patient_id", "care_links", ["patient_id"])

    op.create_table(
        "link_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=6), nullable=False),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("purpose", link_code_purpose, nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_link_codes_code", "link_codes", ["code"])

    op.create_table(
        "care_reminders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("time_of_day", sa.Time(), nullable=False),
        sa.Column("repeat_days", sa.String(), nullable=False),
        sa.Column("requires_confirmation", sa.Boolean(), nullable=False),
        sa.Column("alert_if_missed", sa.Boolean(), nullable=False),
        sa.Column("alert_after_minutes", sa.Integer(), nullable=False),
        sa.Column("audio_file_id", sa.Integer(), sa.ForeignKey("audio_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_care_reminders_patient_id", "care_reminders", ["patient_id"])

    op.create_table(
        "reminder_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reminder_id", sa.Integer(), sa.ForeignKey("care_reminders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(), nullable=False),
        sa.Column("status", reminder_log_status, nullable=False),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
        sa.Column("snoozed_until", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("reminder_id", "scheduled_for", name="uq_reminder_log_occurrence"),
    )
    op.create_index("ix_reminder_logs_reminder_id", "reminder_logs", ["reminder_id"])

    op.create_table(
        "care_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("patient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_type", care_alert_type, nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("reminder_id", sa.Integer(), sa.ForeignKey("care_reminders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("handled_at", sa.DateTime(), nullable=True),
        sa.Column("handled_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_care_alerts_patient_id", "care_alerts", ["patient_id"])


def downgrade() -> None:
    op.drop_index("ix_care_alerts_patient_id", table_name="care_alerts")
    op.drop_table("care_alerts")
    op.drop_index("ix_reminder_logs_reminder_id", table_name="reminder_logs")
    op.drop_table("reminder_logs")
    op.drop_index("ix_care_reminders_patient_id", table_name="care_reminders")
    op.drop_table("care_reminders")
    op.drop_index("ix_link_codes_code", table_name="link_codes")
    op.drop_table("link_codes")
    op.drop_index("ix_care_links_patient_id", table_name="care_links")
    op.drop_index("ix_care_links_caretaker_id", table_name="care_links")
    op.drop_table("care_links")
    op.drop_column("messages", "added_by_user_id")
    op.drop_column("users", "role")

    bind = op.get_bind()
    for enum in reversed(ENUMS):
        enum.drop(bind, checkfirst=True)
