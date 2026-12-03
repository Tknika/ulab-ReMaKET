"""012 gateways

Revision ID: 012
Revises: 011
Create Date: 2026-11-28

Gateways de las maquetas remotas: equipos (MikroTik) que conectan la LAN de una
maqueta con IsardVDI mediante una Remote VPN. Ver docs/GATEWAYS.md.

- ``gateways``: alta con código de un solo uso y secreto propio (de ambos solo
  se guarda el SHA-256), último estado que envía, conexión con IsardVDI
  (subred publicada, grupo y ``.conf`` cifrado), configuración aplicada,
  y contraseña de ``admin`` custodiada (cifrada).
- Red local de cada maqueta (``mockups.lan_*``) y sus equipos con IP fija
  (``mockup_devices``), con su último estado.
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
    # ── Red local de las maquetas ───────────────────────────────────────────
    op.add_column(
        "mockups",
        sa.Column("lan_subnet", sa.String(), server_default="192.168.88.0/24", nullable=False),
    )
    op.add_column(
        "mockups",
        sa.Column("lan_router_ip", sa.String(), server_default="192.168.88.1", nullable=False),
    )
    op.add_column(
        "mockups",
        sa.Column("lan_dhcp_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "mockups",
        sa.Column("lan_dhcp_start", sa.String(), server_default="192.168.88.100", nullable=False),
    )
    op.add_column(
        "mockups",
        sa.Column("lan_dhcp_end", sa.String(), server_default="192.168.88.199", nullable=False),
    )
    op.create_table(
        "mockup_devices",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("mockup_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("ip", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reachable", sa.Boolean(), nullable=True),
        _datetime("checked_at"),
        sa.ForeignKeyConstraint(["mockup_id"], ["mockups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mockup_id", "ip", name="uq_mockup_device_ip"),
        sa.CheckConstraint("position >= 0", name="ck_mockup_devices_position_non_negative"),
    )
    op.create_index("ix_mockup_devices_mockup_id", "mockup_devices", ["mockup_id"])

    # ── Gateways ────────────────────────────────────────────────────────────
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
        # Configuración
        sa.Column("lan_interface", sa.String(), server_default="bridge", nullable=False),
        sa.Column("config_applied", sa.String(), nullable=True),
        _datetime("config_applied_at"),
        sa.Column("config_error", sa.Text(), nullable=True),
        _datetime("config_error_at"),
        # Contraseña de admin custodiada
        sa.Column("admin_password_encrypted", sa.Text(), nullable=True),
        sa.Column("admin_password_previous_encrypted", sa.Text(), nullable=True),
        _datetime("admin_password_confirmed_at"),
        _datetime("admin_password_set_at"),
        _datetime("admin_password_revealed_at"),
        sa.Column("admin_password_revealed_by_id", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        _datetime("updated_at"),
        sa.ForeignKeyConstraint(
            ["training_center_id"], ["training_centers.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["mockup_id"], ["mockups.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["admin_password_revealed_by_id"], ["users.id"], ondelete="SET NULL"
        ),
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
    op.drop_index("ix_mockup_devices_mockup_id", table_name="mockup_devices")
    op.drop_table("mockup_devices")
    for column in ("lan_dhcp_end", "lan_dhcp_start", "lan_dhcp_enabled", "lan_router_ip", "lan_subnet"):
        op.drop_column("mockups", column)
