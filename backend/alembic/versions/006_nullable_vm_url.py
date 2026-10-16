"""006 make virtual_machine_url nullable

Revision ID: 006
Revises: 005
Create Date: 2026-05-30
"""

from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("mockups", "virtual_machine_url", nullable=True)


def downgrade() -> None:
    # Set empty string for any existing NULLs before making NOT NULL
    op.execute("UPDATE mockups SET virtual_machine_url = '' WHERE virtual_machine_url IS NULL")
    op.alter_column("mockups", "virtual_machine_url", nullable=False)
