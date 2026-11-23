"""011 IsardVDI integration

Revision ID: 011
Revises: 010
Create Date: 2026-11-24

Integración con IsardVDI: cada reserva tiene su propia máquina virtual y
ReMaKET gestiona los grupos y las cuentas de su categoría de IsardVDI.

- vm_deployments: máquina de cada reserva y su ciclo de vida, con el enlace de
  acceso mientras el alumno tiene acceso (se borra al cortarlo).
- isard_templates: copia del catálogo de plantillas que mantiene el worker.
- linked_accounts: cuenta de cada usuario de ReMaKET en IsardVDI.
- password_outbox: contraseñas pendientes de aplicar en IsardVDI, cifradas con
  la clave pública del worker.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "011"
down_revision: Union[str, None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DEPLOYMENT_STATUSES = ("PENDING", "PROVISIONING", "READY", "CLEANING", "CLEANED", "FAILED")
_LINKED_STATUSES = ("NEEDS_PASSWORD", "LINKED", "ERROR", "DISABLED")


def upgrade() -> None:
    # ── Máquinas de las reservas ──────────────────────────────────────────
    op.create_table(
        "vm_deployments",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("reservation_id", sa.String(), nullable=False),
        sa.Column(
            "status", sa.Enum(*_DEPLOYMENT_STATUSES, name="deploymentstatus"), nullable=False
        ),
        sa.Column("isard_deployment_id", sa.String(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("notify_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("provisioning_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provisioned_at", sa.DateTime(timezone=True), nullable=True),
        # Enlace de acceso, solo mientras el alumno tiene acceso a la máquina.
        sa.Column("access_url", sa.Text(), nullable=True),
        sa.Column("access_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cleaned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        # RESTRICT: borrar una reserva con máquina la dejaría huérfana en IsardVDI.
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["reservations.id"],
            name="vm_deployments_reservation_id_fkey",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reservation_id"),
    )
    op.create_index(
        "ix_vm_deployments_status_next", "vm_deployments", ["status", "next_attempt_at"]
    )

    # ── Catálogo de plantillas ────────────────────────────────────────────
    op.create_table(
        "isard_templates",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.String(), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_isard_templates_owner_id", "isard_templates", ["owner_id"])

    # ── Cuentas vinculadas ────────────────────────────────────────────────
    op.create_table(
        "linked_accounts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=True),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=True),
        sa.Column("username", sa.String(), nullable=True),
        sa.Column(
            "status", sa.Enum(*_LINKED_STATUSES, name="linkedaccountstatus"), nullable=False
        ),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider", name="uq_linked_account_user"),
    )
    op.create_index("ix_linked_accounts_user_id", "linked_accounts", ["user_id"])
    op.create_index("ix_linked_accounts_external_id", "linked_accounts", ["external_id"])

    op.create_table(
        "password_outbox",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider", name="uq_password_outbox_user"),
    )


def downgrade() -> None:
    op.drop_table("password_outbox")
    op.drop_index("ix_linked_accounts_external_id", table_name="linked_accounts")
    op.drop_index("ix_linked_accounts_user_id", table_name="linked_accounts")
    op.drop_table("linked_accounts")
    sa.Enum(name="linkedaccountstatus").drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_isard_templates_owner_id", table_name="isard_templates")
    op.drop_table("isard_templates")

    op.drop_index("ix_vm_deployments_status_next", table_name="vm_deployments")
    op.drop_table("vm_deployments")
    sa.Enum(name="deploymentstatus").drop(op.get_bind(), checkfirst=True)
