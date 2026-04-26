"""Add default agent with ID 1

Revision ID: 3e7f5a2b1c4d
Revises: 2d171edc5820
Create Date: 2026-04-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3e7f5a2b1c4d'
down_revision: Union[str, None] = '2d171edc5820'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Insert default agent with ID 1
    op.execute(
        sa.text(
            """
            INSERT INTO agents (id, name, system_prompt) 
            VALUES (1, 'Default Agent', 'You are a helpful assistant.')
            ON CONFLICT (id) DO NOTHING;
            """
        )
    )


def downgrade() -> None:
    # Delete the default agent
    op.execute(
        sa.text(
            """
            DELETE FROM agents WHERE id = 1 AND name = 'Default Agent';
            """
        )
    )
