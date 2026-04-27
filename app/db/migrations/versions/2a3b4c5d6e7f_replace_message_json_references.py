"""Replace message JSON references with normalized table

Revision ID: 2a3b4c5d6e7f
Revises: 1c2d3e4f5a6b
Create Date: 2026-04-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2a3b4c5d6e7f"
down_revision: Union[str, None] = "1c2d3e4f5a6b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_references",
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "referenced_message_id",
            sa.Integer(),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, referenced_user_message_ids FROM messages WHERE referenced_user_message_ids IS NOT NULL"
        )
    ).fetchall()

    insert_stmt = sa.text(
        "INSERT INTO message_references (message_id, referenced_message_id) VALUES (:message_id, :referenced_message_id)"
    )
    for row in rows:
        referenced_ids = row[1] or []
        for referenced_message_id in referenced_ids:
            connection.execute(
                insert_stmt,
                {"message_id": row[0], "referenced_message_id": int(referenced_message_id)},
            )

    op.drop_column("messages", "retrieval_diagnostics")
    op.drop_column("messages", "referenced_user_message_ids")


def downgrade() -> None:
    op.add_column("messages", sa.Column("referenced_user_message_ids", sa.JSON(), nullable=True))
    op.add_column("messages", sa.Column("retrieval_diagnostics", sa.JSON(), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT message_id, referenced_message_id FROM message_references ORDER BY message_id, referenced_message_id"
        )
    ).fetchall()

    grouped: dict[int, list[int]] = {}
    for message_id, referenced_message_id in rows:
        grouped.setdefault(int(message_id), []).append(int(referenced_message_id))

    for message_id, referenced_ids in grouped.items():
        connection.execute(
            sa.text(
                "UPDATE messages SET referenced_user_message_ids = :referenced_user_message_ids WHERE id = :message_id"
            ),
            {"message_id": message_id, "referenced_user_message_ids": referenced_ids},
        )

    op.drop_table("message_references")