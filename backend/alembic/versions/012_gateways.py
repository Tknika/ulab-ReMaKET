"""012 gateways

Revision ID: 012
Revises: 011
Create Date: 2026-11-28

Gateways de las maquetas remotas: equipos (MikroTik) que conectan la LAN de una
maqueta con IsardVDI mediante una Remote VPN. Ver docs/GATEWAYS.md.

``gateways``: alta con código de un solo uso y secreto propio (de ambos solo se
guarda el SHA-256), último estado que envía y conexión con IsardVDI (subred
publicada, grupo y ``.conf`` cifrado).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _datetime(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    op.create_table(
        "gateways",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("training_center_id", sa.String(), nullable=True),
        sa.Column("mockup_id", sa.String(), nullable=True),
        # Alta y autenticación
        sa.Column("enrollment_token_hash", sa.String(), nullable=True),
        _datetime("enrollment_expires_at"),
        sa.Column("secret_hash", sa.String(), nullable=True),
        _datetime("enrolled_at"),
        # Último estado
        _datetime("last_seen_at"),
        sa.Column("serial", sa.String(), nullable=True),
        sa.Column("model", sa.String(), nullable=True),
        sa.Column("routeros_version", sa.String(), nullable=True),
        sa.Column("agent_version", sa.Integer(), nullable=True),
        sa.Column("wan_address", sa.String(), nullable=True),
        sa.Column("uptime_seconds", sa.Integer(), nullable=True),
        sa.Column("cpu_load", sa.Integer(), nullable=True),
        sa.Column("free_memory", sa.Integer(), nullable=True),
        sa.Column("tunnel_peers", sa.Integer(), nullable=True),
        _datetime("tunnel_handshake_at"),
        # IsardVDI
        sa.Column("published_subnet", sa.String(), nullable=True),
        sa.Column("isard_group_id", sa.String(), nullable=True),
        sa.Column("isard_member_id", sa.String(), nullable=True),
        sa.Column("vpn_conf_encrypted", sa.Text(), nullable=True),
        sa.Column("vpn_address", sa.String(), nullable=True),
        sa.Column("vpn_endpoint", sa.String(), nullable=True),
        _datetime("vpn_configured_at"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        _datetime("updated_at"),
        sa.ForeignKeyConstraint(
            ["training_center_id"], ["training_centers.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["mockup_id"], ["mockups.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("mockup_id"),
        sa.UniqueConstraint("enrollment_token_hash"),
        sa.UniqueConstraint("secret_hash"),
        sa.UniqueConstraint("published_subnet"),
        sa.UniqueConstraint("vpn_address"),
    )
    op.create_index("ix_gateways_training_center_id", "gateways", ["training_center_id"])


def downgrade() -> None:
    op.drop_index("ix_gateways_training_center_id", table_name="gateways")
    op.drop_table("gateways")
