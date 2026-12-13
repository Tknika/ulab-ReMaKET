"""Estado de la máquina virtual de cada reserva, tal como se muestra en ReMaKET.

Lo ven el alumno en «Mis reservas» y el profesorado del centro de la maqueta en
su listado de reservas. El enlace de acceso (``access_url``) lo guarda el
worker solo mientras el alumno tiene acceso y lo borra al cortarlo; fuera de
ese periodo no se muestra (ni funcionaría).
"""

from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.integrations.isard import get_isard_settings
from app.models import Reservation, VmDeployment
from app.models.enums import DeploymentStatus, ReservationStatus
from app.schemas.reservation import ReservationVmInfo
from app.services.vm_schedule import Margins, access_from

_STATUS = {
    DeploymentStatus.PENDING: "preparing",
    DeploymentStatus.PROVISIONING: "preparing",
    DeploymentStatus.FAILED: "failed",
    DeploymentStatus.CLEANING: "ended",
    DeploymentStatus.CLEANED: "ended",
}


def vm_info(
    db: Session, reservations: Sequence[Reservation], now: datetime | None = None
) -> dict[str, ReservationVmInfo | None]:
    """Estado de la máquina de cada reserva (``None`` si no tiene ni tendrá)."""
    now = now or datetime.now(timezone.utc)
    settings = get_isard_settings()
    margins = Margins.from_minutes(settings.lead_minutes, settings.grace_minutes)
    deployments = {
        d.reservation_id: d
        for d in db.query(VmDeployment).filter(
            VmDeployment.reservation_id.in_([r.id for r in reservations])
        )
    }
    result: dict[str, ReservationVmInfo | None] = {}
    for reservation in reservations:
        result[reservation.id] = _info(db, reservation, deployments.get(reservation.id), now, margins)
    return result


def _info(
    db: Session,
    reservation: Reservation,
    dep: VmDeployment | None,
    now: datetime,
    margins: Margins,
) -> ReservationVmInfo | None:
    cancelled = (
        reservation.status == ReservationStatus.CANCELLED or reservation.slot.is_cancelled
    )
    if dep is None:
        if (
            cancelled
            or not reservation.mockup.isard_template_id
            or now >= reservation.slot.ends_at
        ):
            return None
        # Ya es la hora de crearla, pero el worker aún no ha pasado: lo hará
        # en su próxima vuelta. Hasta que cree el despliegue no se dice que se
        # está preparando (si el worker está caído, no sería cierto).
        created = now >= reservation.slot.starts_at - margins.lead
        return ReservationVmInfo(
            status="queued" if created else "scheduled", access_url=None,
            access_from=_pending_access(db, reservation, now, margins),
        )
    if cancelled:
        return ReservationVmInfo(status="ended", access_url=None, access_from=None)
    if dep.status == DeploymentStatus.READY:
        if dep.access_url:
            return ReservationVmInfo(status="ready", access_url=dep.access_url, access_from=None)
        return ReservationVmInfo(
            status="waiting", access_url=None,
            access_from=_pending_access(db, reservation, now, margins),
        )
    status = _STATUS[dep.status]
    waiting_for = _pending_access(db, reservation, now, margins) if status == "preparing" else None
    return ReservationVmInfo(status=status, access_url=None, access_from=waiting_for)


def _pending_access(
    db: Session, reservation: Reservation, now: datetime, margins: Margins
) -> datetime | None:
    """Hora a la que se abrirá el acceso, o ``None`` si ya ha llegado.

    Nunca se anuncia una hora pasada (p. ej. al reservar una franja ya
    empezada): el acceso se está abriendo y la web lo dice sin hora.
    """
    when = access_from(db, reservation, margins)
    return when if when > now else None
