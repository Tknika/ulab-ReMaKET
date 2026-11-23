"""Calendario de las máquinas virtuales de las reservas.

Una maqueta física la usa un alumno cada vez. A partir de esa regla:

- La máquina se crea y arranca ``lead_minutes`` antes de la franja, para que
  esté lista sin esperas.
- **Acceso desde**: ``lead_minutes`` antes del inicio si la maqueta está libre;
  si otro alumno la tiene reservada justo antes, cuando termina su franja.
  Nunca más tarde del inicio de la propia franja.
- **Acceso hasta**: ``grace_minutes`` después del final si la maqueta queda
  libre; si otro alumno la tiene reservada a continuación, cuando empieza su
  franja. Nunca antes del final de la propia franja.

Al terminar el acceso la máquina se oculta (con eso el enlace deja de
funcionar), se para y se elimina. Las reservas del mismo alumno no se cuentan como "otro alumno".
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AvailabilitySlot, Reservation
from app.models.enums import ReservationStatus


def aware(dt: datetime) -> datetime:
    """Las fechas sin zona (SQLite) se interpretan como UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Margins:
    lead: timedelta
    grace: timedelta

    @classmethod
    def from_minutes(cls, lead: int, grace: int) -> "Margins":
        return cls(timedelta(minutes=lead), timedelta(minutes=grace))


def _neighbours(db: Session, reservation: Reservation):
    """Reservas activas de otros alumnos en la misma maqueta."""
    return (
        db.query(AvailabilitySlot)
        .join(Reservation, Reservation.slot_id == AvailabilitySlot.id)
        .filter(
            Reservation.mockup_id == reservation.mockup_id,
            Reservation.student_id != reservation.student_id,
            Reservation.status != ReservationStatus.CANCELLED,
            AvailabilitySlot.is_cancelled.is_(False),
        )
    )


def access_from(db: Session, reservation: Reservation, margins: Margins) -> datetime:
    starts = aware(reservation.slot.starts_at)
    earliest = starts - margins.lead
    previous_end = (
        _neighbours(db, reservation)
        .filter(
            AvailabilitySlot.starts_at < reservation.slot.starts_at,
            AvailabilitySlot.ends_at > earliest,
        )
        .with_entities(func.max(AvailabilitySlot.ends_at))
        .scalar()
    )
    if previous_end is not None:
        earliest = max(earliest, aware(previous_end))
    return min(earliest, starts)


def access_until(db: Session, reservation: Reservation, margins: Margins) -> datetime:
    ends = aware(reservation.slot.ends_at)
    latest = ends + margins.grace
    next_start = (
        _neighbours(db, reservation)
        .filter(
            AvailabilitySlot.starts_at > reservation.slot.starts_at,
            AvailabilitySlot.starts_at < latest,
        )
        .with_entities(func.min(AvailabilitySlot.starts_at))
        .scalar()
    )
    if next_start is not None:
        latest = min(latest, aware(next_start))
    return max(latest, ends)


def vm_lifetime(starts_at: datetime, ends_at: datetime, margins: Margins) -> tuple[datetime, datetime]:
    """Intervalo máximo en que la máquina de una franja puede existir."""
    return aware(starts_at) - margins.lead, aware(ends_at) + margins.grace
