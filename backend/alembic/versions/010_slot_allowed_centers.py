"""010 restrict slot reservations to specific training centers

Revision ID: 010
Revises: 009
Create Date: 2026-09-24

Añade la tabla de asociación `slot_allowed_centers`, que limita la reserva de
un hueco al alumnado de uno o varios centros concretos.

SEGURIDAD DE DATOS
------------------
Operación puramente aditiva: crea una tabla nueva y no modifica ninguna
columna ni fila existente. Los huecos sin filas en esta tabla siguen
abiertos a cualquier centro (comportamiento actual), por lo que no hace
falta backfill.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "slot_allowed_centers",
        sa.Column("slot_id", sa.String(), nullable=False),
        sa.Column("training_center_id", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["slot_id"], ["availability_slots.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["training_center_id"], ["training_centers.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("slot_id", "training_center_id"),
    )
    # El PK ya indexa (slot_id, training_center_id); este índice acelera el
    # filtro inverso por centro (p. ej. listados por centro).
    op.create_index(
        "ix_slot_allowed_centers_training_center_id",
        "slot_allowed_centers",
        ["training_center_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_slot_allowed_centers_training_center_id",
        table_name="slot_allowed_centers",
    )
    op.drop_table("slot_allowed_centers")
