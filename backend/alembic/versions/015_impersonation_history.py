"""015 historial de suplantaciones

Revision ID: 015
Revises: 014
Create Date: 2026-12-13

``impersonation_sessions`` (una fila por suplantación: quién, a quién, alcance,
inicio, caducidad y fin si lo hay) e ``impersonation_requests`` (método, ruta
y hora de cada petición hecha con su token). Hasta ahora solo quedaban en el
log de la API (``AUDIT``). La administración los consulta en «Administración →
Suplantaciones»; ``retention-worker`` borra los de más de
``IMPERSONATION_RETENTION_DAYS``. Ver «Suplantación» en docs/APLICACION.md.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "015"
down_revision: Union[str, None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# El tipo ``role`` ya existe (001, tabla ``users``).
ROLE = postgresql.ENUM("ADMIN", "TEACHER", "STUDENT", name="role", create_type=False)


def upgrade() -> None:
    op.create_table(
        "impersonation_sessions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=True),
        sa.Column("actor_email", sa.String(), nullable=False),
        sa.Column("actor_role", ROLE, nullable=False),
        sa.Column("user_id", sa.String(), nullable=True),
        sa.Column("user_email", sa.String(), nullable=False),
        sa.Column("user_role", ROLE, nullable=False),
        sa.Column("read_only", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_impersonation_sessions_actor_id", "impersonation_sessions", ["actor_id"])
    op.create_index("ix_impersonation_sessions_user_id", "impersonation_sessions", ["user_id"])
    op.create_index("ix_impersonation_sessions_started_at", "impersonation_sessions", ["started_at"])

    op.create_table(
        "impersonation_requests",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=2048), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["impersonation_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_impersonation_requests_session_id", "impersonation_requests", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_impersonation_requests_session_id", table_name="impersonation_requests")
    op.drop_table("impersonation_requests")
    op.drop_index("ix_impersonation_sessions_started_at", table_name="impersonation_sessions")
    op.drop_index("ix_impersonation_sessions_user_id", table_name="impersonation_sessions")
    op.drop_index("ix_impersonation_sessions_actor_id", table_name="impersonation_sessions")
    op.drop_table("impersonation_sessions")
