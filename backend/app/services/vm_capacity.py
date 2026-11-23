"""Control de capacidad de IsardVDI al reservar.

IsardVDI admite un número limitado de máquinas encendidas a la vez
(``ISARD_MAX_CONCURRENT_VMS``, que debe coincidir con la cuota de la categoría
de Remaket). Una reserva en una maqueta con plantilla ocupa una máquina durante
toda su vida: desde ``lead_minutes`` antes de la franja hasta ``grace_minutes``
después. Al reservar se comprueba que, en ningún instante de esa vida, se
supere el límite contando las reservas ya existentes.
"""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.integrations.isard import IsardSettings, get_isard_settings
from app.models import AvailabilitySlot, Mockup, Reservation
from app.models.enums import ReservationStatus
from app.services.vm_schedule import Margins, vm_lifetime

#: Serializa las comprobaciones concurrentes (PostgreSQL), igual que el bloqueo
#: del hueco serializa su aforo.
_LOCK_KEY = 0x564D434150  # "VMCAP"


def _peak(intervals: list[tuple[datetime, datetime]]) -> int:
    """Máximo de intervalos solapados en un mismo instante."""
    events = sorted(
        [(start, 1) for start, _ in intervals] + [(end, -1) for _, end in intervals],
        # A igual instante, primero las salidas: [10-12) y [12-14) no se solapan.
        key=lambda event: (event[0], event[1]),
    )
    active = peak = 0
    for _, delta in events:
        active += delta
        peak = max(peak, active)
    return peak


def ensure_vm_capacity(
    db: Session, slot: AvailabilitySlot, settings: IsardSettings | None = None
) -> None:
    settings = settings or get_isard_settings()
    limit = settings.max_concurrent_vms
    if limit <= 0 or not slot.mockup.isard_template_id:
        return
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})

    margins = Margins.from_minutes(settings.lead_minutes, settings.grace_minutes)
    start, end = vm_lifetime(slot.starts_at, slot.ends_at, margins)
    rows = (
        db.query(AvailabilitySlot.starts_at, AvailabilitySlot.ends_at)
        .select_from(Reservation)
        .join(AvailabilitySlot, Reservation.slot_id == AvailabilitySlot.id)
        .join(Mockup, Reservation.mockup_id == Mockup.id)
        .filter(
            Reservation.status != ReservationStatus.CANCELLED,
            AvailabilitySlot.is_cancelled.is_(False),
            Mockup.isard_template_id.isnot(None),
            # Vidas que se cruzan con la de la nueva reserva.
            AvailabilitySlot.starts_at < end + margins.lead,
            AvailabilitySlot.ends_at > start - margins.grace,
        )
        .all()
    )
    others = []
    for starts_at, ends_at in rows:
        other_start, other_end = vm_lifetime(starts_at, ends_at, margins)
        clipped = (max(other_start, start), min(other_end, end))
        if clipped[0] < clipped[1]:
            others.append(clipped)
    if _peak(others) + 1 > limit:
        raise HTTPException(
            status_code=409,
            detail="No quedan máquinas virtuales disponibles en esa franja",
        )
