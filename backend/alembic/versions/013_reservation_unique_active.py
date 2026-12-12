"""013 reserva única solo entre las no anuladas

Revision ID: 013
Revises: 012
Create Date: 2026-12-12

``uq_slot_student`` impedía volver a reservar una franja en la que el alumno
tenía una reserva anulada (el ``INSERT`` fallaba con un 500). Se sustituye por
un índice único parcial que solo cuenta las reservas no anuladas: la anulada se
queda como historial y la nueva es una fila nueva con su propia máquina.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "013"
down_revision: Union[str, None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_slot_student", "reservations", type_="unique")
    op.create_index(
        "uq_slot_student_active",
        "reservations",
        ["slot_id", "student_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'CANCELLED'"),
    )


def downgrade() -> None:
    # Falla si ya hay una franja con una reserva anulada y otra posterior del
    # mismo alumno: habría que borrar antes las anuladas repetidas.
    op.drop_index("uq_slot_student_active", table_name="reservations")
    op.create_unique_constraint("uq_slot_student", "reservations", ["slot_id", "student_id"])
