"""El trabajo de ``isard-worker``: los cambios que le despiertan (``worker:isard``).

Qué le despierta se decide aquí y no en el worker (``app/workers/isard.py``),
para que cualquier proceso que publique tenga estas reglas. Llevan el mismo
tipo e ids que las de las pantallas (``screens``): en una transacción sale un
solo mensaje, con la audiencia de todas.
"""

from __future__ import annotations

from app.events import Rule, one, register, to, worker
from app.models import Gateway, Mockup, PasswordOutbox, Reservation

#: ``isard-worker``: contraseñas en cola, reservas, maquetas y gateways por sincronizar.
ISARD_WORKER = worker("isard")

register(
    # Contraseña nueva en cola (la API la sustituye en la misma fila).
    Rule(
        PasswordOutbox,
        "linked_account.changed",
        keys=("provider",),
        ids=one("provider"),
        audience=to(ISARD_WORKER),
        columns=frozenset({"sealed"}),
    ),
    # Reserva nueva, anulada o cambiada de franja: su máquina.
    Rule(
        Reservation,
        "reservation.changed",
        keys=("id",),
        ids=one("id", "reservation_id"),
        audience=to(ISARD_WORKER),
        columns=frozenset({"status", "slot_id"}),
    ),
    # Maqueta con plantilla: su usuario de IsardVDI.
    Rule(
        Mockup,
        "mockup.changed",
        keys=("id",),
        ids=one("id", "mockup_id"),
        audience=to(ISARD_WORKER),
        columns=frozenset({"isard_template_id"}),
    ),
    # Gateway nuevo o reasignado: su grupo y su miembro.
    Rule(
        Gateway,
        "gateway.changed",
        keys=("id",),
        ids=one("id", "gateway_id"),
        audience=to(ISARD_WORKER),
        columns=frozenset({"mockup_id", "isard_group_id", "isard_member_id"}),
    ),
)
