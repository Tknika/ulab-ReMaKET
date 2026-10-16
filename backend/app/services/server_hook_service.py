from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models.availability_slot import AvailabilitySlot
from app.models.reservation import Reservation
from app.models.enums import ReservationStatus
from app.queries import full_name
from app.schemas.server_hooks import (
    CheckReservationResponse,
    SendVmEmailRequest,
    SendVmEmailResponse,
)
from app.services.notifications import notify_vm_ready

# Ventana de búsqueda: reservas que empiezan en los próximos N minutos
_LOOKAHEAD_MINUTES = 15


def check_upcoming_reservation(db: Session, mockup_id: str) -> CheckReservationResponse:
    """
    Comprueba si existe alguna reserva activa para la maqueta indicada
    cuyo slot comience en los próximos _LOOKAHEAD_MINUTES minutos.
    """
    now = datetime.now(timezone.utc)
    window_end = now + timedelta(minutes=_LOOKAHEAD_MINUTES)

    reservation = (
        db.query(Reservation)
        .join(Reservation.slot)
        .options(
            selectinload(Reservation.slot),
            selectinload(Reservation.student),
            selectinload(Reservation.mockup),
        )
        .filter(
            Reservation.mockup_id == mockup_id,
            Reservation.status != ReservationStatus.CANCELLED,
            AvailabilitySlot.is_cancelled.is_(False),
            AvailabilitySlot.starts_at >= now,
            AvailabilitySlot.starts_at <= window_end,
        )
        .first()
    )

    if reservation is None:
        return CheckReservationResponse(has_reservation=False)

    return CheckReservationResponse(
        has_reservation=True,
        reservation_id=reservation.id,
        mockup_name=reservation.mockup.name,
        student_name=full_name(reservation.student),
        student_email=reservation.student.email,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
    )


def send_vm_access_email(db: Session, dto: SendVmEmailRequest) -> SendVmEmailResponse:
    """
    Localiza la reserva indicada y envía al alumno el email de acceso
    con la URL de la máquina virtual proporcionada por el servidor externo.
    """
    reservation = (
        db.query(Reservation)
        .options(
            selectinload(Reservation.slot),
            selectinload(Reservation.student),
            selectinload(Reservation.mockup),
        )
        .filter(Reservation.id == dto.reservation_id)
        .first()
    )

    if reservation is None:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")

    if reservation.status == ReservationStatus.CANCELLED:
        raise HTTPException(status_code=409, detail="La reserva ha sido cancelada")

    mockup_url = f"{settings.web_url}/mockups/{reservation.mockup.slug}"

    notify_vm_ready(reservation, dto.vm_url, mockup_url)

    return SendVmEmailResponse(message="Email enviado correctamente")
