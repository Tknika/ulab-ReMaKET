"""012 gateways

Revision ID: 012
Revises: 011
Create Date: 2026-11-28

Gateways de las maquetas remotas: equipos (MikroTik) que conectan la LAN de una
maqueta con IsardVDI mediante una Remote VPN. Ver docs/GATEWAYS.md.

- ``gateways``: alta con código de un solo uso y secreto propio (de ambos solo
  se guarda el SHA-256), último estado que envía, conexión con IsardVDI
  (subred publicada, grupo y ``.conf`` cifrado), configuración aplicada,
  contraseña de ``admin`` custodiada (cifrada), avisos, acciones remotas y
  último registro.
- Red local de cada maqueta (``mockups.lan_*``) y sus equipos con IP fija
  (``mockup_devices``), con su último estado.
- ``gateway_backups``: copias de la configuración de cada gateway.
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
        # Heartbeat
        sa.Column("heartbeat_interval", sa.Integer(), nullable=True),
        sa.Column("heartbeat_interval_sent", sa.Integer(), nullable=True),
        sa.Column("heartbeat_expected_gap", sa.Integer(), nullable=True),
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
        # Avisos
        _datetime("alert_offline_since"),
        _datetime("alert_tunnel_down_since"),
        sa.Column("alert_config_error", sa.Text(), nullable=True),
        # Contraseña de admin custodiada
        sa.Column("admin_password_encrypted", sa.Text(), nullable=True),
        sa.Column("admin_password_previous_encrypted", sa.Text(), nullable=True),
        _datetime("admin_password_confirmed_at"),
        _datetime("admin_password_set_at"),
        _datetime("admin_password_revealed_at"),
        sa.Column("admin_password_revealed_by_id", sa.String(), nullable=True),
        # Acciones remotas y registro
        sa.Column("pending_action", sa.String(length=16), nullable=True),
        _datetime("pending_action_at"),
        sa.Column("pending_action_by_id", sa.String(), nullable=True),
        sa.Column("last_action", sa.String(length=16), nullable=True),
        _datetime("last_action_at"),
        sa.Column("log_lines", sa.JSON(), nullable=True),
        _datetime("log_received_at"),
        # Copias de la configuración
        _datetime("backup_checked_at"),
        _datetime("backup_requested_at"),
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
        sa.ForeignKeyConstraint(["pending_action_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("mockup_id"),
        sa.UniqueConstraint("enrollment_token_hash"),
        sa.UniqueConstraint("secret_hash"),
        sa.UniqueConstraint("published_subnet"),
        sa.UniqueConstraint("vpn_address"),
    )
    op.create_index("ix_gateways_training_center_id", "gateways", ["training_center_id"])

    # ── Copias de la configuración ──────────────────────────────────────────
    op.create_table(
        "gateway_backups",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("gateway_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("routeros_version", sa.String(length=64), nullable=True),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("manual_change", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("changed_sections", sa.JSON(), nullable=True),
        _datetime("notified_at"),
        _datetime("reviewed_at"),
        sa.Column("reviewed_by_id", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["gateway_id"], ["gateways.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gateway_backups_gateway_id", "gateway_backups", ["gateway_id"])


def downgrade() -> None:
    op.drop_index("ix_gateway_backups_gateway_id", table_name="gateway_backups")
    op.drop_table("gateway_backups")
    op.drop_index("ix_gateways_training_center_id", table_name="gateways")
    op.drop_table("gateways")
    op.drop_index("ix_mockup_devices_mockup_id", table_name="mockup_devices")
    op.drop_table("mockup_devices")
    for column in ("lan_dhcp_end", "lan_dhcp_start", "lan_dhcp_enabled", "lan_router_ip", "lan_subnet"):
        op.drop_column("mockups", column)
