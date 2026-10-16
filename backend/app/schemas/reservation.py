from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import ReservationStatus
from app.schemas.base import CancellationRequest


class CreateReservationRequest(BaseModel):
    slot_id: str

    model_config = {"extra": "forbid"}


class ReservationMockupInfo(BaseModel):
    id: str
    slug: str
    name: str
    image_url: str | None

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


class ReservationListItem(BaseModel):
    id: str
    status: ReservationStatus
    cancellation_reason: str | None
    created_at: datetime
    mockup: ReservationMockupInfo
    slot: ReservationSlotInfo

    model_config = ConfigDict(from_attributes=True)


class TeacherReservationListItem(BaseModel):
    id: str
    status: ReservationStatus
    cancellation_reason: str | None
    created_at: datetime
    mockup: ReservationMockupInfo
    slot: ReservationSlotInfo
    student: ReservationStudentInfo

    model_config = ConfigDict(from_attributes=True)


class CancelReservationByTeacherRequest(CancellationRequest):
    """Cancelación de una reserva por parte del profesor."""


class BulkCancelReservationsRequest(CancellationRequest):
    """Cancelación masiva de reservas por parte del profesor."""

    reservation_ids: list[str]
