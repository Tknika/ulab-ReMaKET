"""Consultas y helpers de acceso a datos reutilizables.

Concentran los patrones que antes estaban copiados en varios services:
las cadenas de `selectinload` de Mockup, los conteos de reservas (que
además provocaban N+1 al ejecutarse dentro de bucles) y los filtros por
centro.
"""

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AvailabilitySlot,
    Mockup,
    MockupImage,
    MockupResource,
    Reservation,
    TrainingCenter,
    User,
)
from app.models.enums import ReservationStatus, Role

# ── Cadenas de eager loading ──────────────────────────────────────────────────

#: Relaciones necesarias para un listado público o de gestión de maquetas.
MOCKUP_EAGER_LIST = (
    selectinload(Mockup.training_center),
    selectinload(Mockup.images),
    selectinload(Mockup.translations),
)

#: Relaciones necesarias para el detalle completo de una maqueta.
MOCKUP_EAGER_DETAIL = (
    selectinload(Mockup.training_center),
    selectinload(Mockup.translations),
    selectinload(Mockup.images),
    selectinload(Mockup.resources).selectinload(MockupResource.translations),
    selectinload(Mockup.availability_slots),
)

#: Solo los recursos docentes (vista previa para profesorado).
MOCKUP_EAGER_TEACHING = (
    selectinload(Mockup.resources).selectinload(MockupResource.translations),
)

#: Relaciones necesarias para construir una reserva (con alumno y centro).
RESERVATION_EAGER = (
    selectinload(Reservation.mockup).selectinload(Mockup.images),
    selectinload(Reservation.mockup).selectinload(Mockup.gateway),
    selectinload(Reservation.mockup).selectinload(Mockup.devices),
    selectinload(Reservation.slot),
    selectinload(Reservation.student).selectinload(User.training_center),
)

#: Un hueco junto con su maqueta.
SLOT_WITH_MOCKUP = (selectinload(AvailabilitySlot.mockup),)


# ── Helpers de presentación ───────────────────────────────────────────────────


def first_image_url(images: list[MockupImage]) -> str | None:
    """Devuelve la URL de la imagen con menor `position`, o None."""
    if not images:
        return None
    return sorted(images, key=lambda i: i.position)[0].url


def full_name(user: User) -> str:
    """Nombre completo sin espacios sobrantes."""
    return f"{user.first_name} {user.last_name}".strip()


# ── Conteos ───────────────────────────────────────────────────────────────────


def count_active_reservations_for_slot(db: Session, slot_id: str) -> int:
    """Número de reservas no canceladas de un hueco."""
    return (
        db.query(Reservation)
        .filter(
            Reservation.slot_id == slot_id,
            Reservation.status != ReservationStatus.CANCELLED,
        )
        .count()
    )


def active_reservations_count_by_slot(db: Session, slot_ids: list[str]) -> dict[str, int]:
    """Conteo de reservas activas por hueco en una sola consulta.

    Evita el N+1 que se producía al contar dentro del bucle de huecos.
    """
    if not slot_ids:
        return {}
    rows = (
        db.query(Reservation.slot_id, func.count(Reservation.id))
        .filter(
            Reservation.slot_id.in_(slot_ids),
            Reservation.status != ReservationStatus.CANCELLED,
        )
        .group_by(Reservation.slot_id)
        .all()
    )
    return {slot_id: count for slot_id, count in rows}


def reservations_count_by_mockup(db: Session, mockup_ids: list[str]) -> dict[str, int]:
    """Conteo total de reservas por maqueta en una sola consulta."""
    if not mockup_ids:
        return {}
    rows = (
        db.query(Reservation.mockup_id, func.count(Reservation.id))
        .filter(Reservation.mockup_id.in_(mockup_ids))
        .group_by(Reservation.mockup_id)
        .all()
    )
    return {mockup_id: count for mockup_id, count in rows}


def slots_count_by_mockup(db: Session, mockup_ids: list[str]) -> dict[str, int]:
    """Conteo de huecos por maqueta en una sola consulta."""
    if not mockup_ids:
        return {}
    rows = (
        db.query(AvailabilitySlot.mockup_id, func.count(AvailabilitySlot.id))
        .filter(AvailabilitySlot.mockup_id.in_(mockup_ids))
        .group_by(AvailabilitySlot.mockup_id)
        .all()
    )
    return {mockup_id: count for mockup_id, count in rows}


def active_reservations_for_slot(db: Session, slot_id: str) -> list[Reservation]:
    """Reservas no canceladas de un hueco."""
    return (
        db.query(Reservation)
        .filter(
            Reservation.slot_id == slot_id,
            Reservation.status != ReservationStatus.CANCELLED,
        )
        .all()
    )


# ── Filtros por centro y usuario ──────────────────────────────────────────────


def teachers_of_center(db: Session, training_center_id: str | None) -> list[User]:
    """Profesores activos de un centro."""
    if training_center_id is None:
        return []
    return (
        db.query(User)
        .filter(
            User.training_center_id == training_center_id,
            User.role == Role.TEACHER,
            User.is_active.is_(True),
        )
        .all()
    )


def active_admins(db: Session) -> list[User]:
    """Administradores activos de la plataforma."""
    return db.query(User).filter(User.role == Role.ADMIN, User.is_active.is_(True)).all()


def center_mockup_ids(db: Session, training_center_id: str | None) -> list[str]:
    """IDs de las maquetas de un centro."""
    if training_center_id is None:
        return []
    rows = (
        db.query(Mockup.id).filter(Mockup.training_center_id == training_center_id).all()
    )
    return [row.id for row in rows]


def code_exists(
    db: Session, code: str, *, exclude_center_id: str | None = None
) -> bool:
    """Indica si ya existe un centro con ese código (excluyendo uno opcional)."""
    query = db.query(TrainingCenter).filter(TrainingCenter.code == code)
    if exclude_center_id is not None:
        query = query.filter(TrainingCenter.id != exclude_center_id)
    return query.first() is not None
