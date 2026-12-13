from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.enums import ReservationStatus
from app.schemas.base import CancellationRequest


class CreateReservationRequest(BaseModel):
    slot_id: str

    model_config = {"extra": "forbid"}


class ReservationDeviceInfo(BaseModel):
    """Equipo de la maqueta y su dirección desde la máquina de la reserva."""

    name: str
    address: str
    # ¿Responde al ping del gateway? (nulo: sin datos recientes).
    reachable: bool | None = None


class ReservationMockupInfo(BaseModel):
    id: str
    slug: str
    name: str
    image_url: str | None
    # Equipos de la maqueta (vacío si no tiene gateway con subred publicada).
    devices: list[ReservationDeviceInfo] = []

    model_config = ConfigDict(from_attributes=True)


class ReservationSlotInfo(BaseModel):
    id: str
    starts_at: datetime
    ends_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReservationStudentInfo(BaseModel):
    id: str
    first_name: str
    last_name: str
    email: str
    training_center_name: str | None

    model_config = ConfigDict(from_attributes=True)


class ReservationVmInfo(BaseModel):
    """Máquina virtual de la reserva.

    ``status``: ``scheduled`` (se preparará antes de la franja), ``queued`` (ya
    es la hora de prepararla, pero ``isard-worker`` aún no ha empezado),
    ``preparing`` (el worker la está creando y arrancando), ``waiting`` (lista,
    el acceso se abre en ``access_from``), ``ready`` (con ``access_url``),
    ``failed`` o ``ended``. ``access_from`` nunca es una hora pasada: si ya ha
    llegado, es ``None`` (el acceso se está abriendo). En ``queued`` y
    ``preparing`` lo lleva cuando la maqueta está ocupada justo antes y el
    acceso se abre más tarde que la creación de la máquina.
    """

    status: Literal["scheduled", "queued", "preparing", "waiting", "ready", "failed", "ended"]
    access_url: str | None
    access_from: datetime | None


class ReservationListItem(BaseModel):
    id: str
    status: ReservationStatus
    cancellation_reason: str | None
    created_at: datetime
    mockup: ReservationMockupInfo
    slot: ReservationSlotInfo
    # Máquina de IsardVDI de la reserva (None si la maqueta no tiene plantilla).
    vm: ReservationVmInfo | None = None

    model_config = ConfigDict(from_attributes=True)


class TeacherReservationListItem(BaseModel):
    id: str
    status: ReservationStatus
    cancellation_reason: str | None
    created_at: datetime
    mockup: ReservationMockupInfo
    slot: ReservationSlotInfo
    student: ReservationStudentInfo
    vm: ReservationVmInfo | None = None

    model_config = ConfigDict(from_attributes=True)


class CancelReservationByTeacherRequest(CancellationRequest):
    """Cancelación de una reserva por parte del profesor."""


class BulkCancelReservationsRequest(CancellationRequest):
    """Cancelación masiva de reservas por parte del profesor."""

    reservation_ids: list[str]
