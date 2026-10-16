from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, model_validator

from app.schemas.base import CancellationRequest, validate_slot_window


class AllowedCenterResponse(BaseModel):
    """Centro al que se restringe la reserva de un hueco."""

    id: str
    name: str

    model_config = ConfigDict(from_attributes=True)


class CreateAvailabilitySlotRequest(BaseModel):
    starts_at: datetime
    ends_at: datetime
    capacity: int = 1
    recurrence_group: str | None = None
    #: Centros permitidos. Lista vacía = abierto a cualquier centro.
    allowed_center_ids: list[str] = []

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_slot_times(self) -> "CreateAvailabilitySlotRequest":
        validate_slot_window(self.starts_at, self.ends_at)
        return self


class BatchAvailabilityRangeInput(BaseModel):
    start_time: time
    end_time: time

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_range_times(self) -> "BatchAvailabilityRangeInput":
        start_dt = datetime.combine(datetime.min, self.start_time)
        end_dt = datetime.combine(datetime.min, self.end_time)
        validate_slot_window(
            start_dt,
            end_dt,
            end_before_start_message="La hora de fin del rango debe ser posterior a la de inicio",
            too_short_message="Cada rango horario debe tener una duración mínima de 30 minutos",
        )
        return self


class BatchAvailabilityRequest(BaseModel):
    start_date: date
    end_date: date
    weekdays: list[int]  # 0=lunes ... 6=domingo
    ranges: list[BatchAvailabilityRangeInput]
    capacity: int = 1
    recurrence_group: str | None = None
    #: Centros permitidos. Lista vacía = abierto a cualquier centro.
    allowed_center_ids: list[str] = []

    model_config = {"extra": "forbid"}


class CancelSlotRequest(CancellationRequest):
    """Cancelación de un hueco concreto."""


class BulkCancelSlotsRequest(CancellationRequest):
    """Cancelación masiva de huecos."""

    slot_ids: list[str]


class AvailabilitySlotResponse(BaseModel):
    id: str
    mockup_id: str
    starts_at: datetime
    ends_at: datetime
    capacity: int
    recurrence_group: str | None
    is_cancelled: bool
    cancellation_reason: str | None
    created_at: datetime
    allowed_centers: list[AllowedCenterResponse] = []

    model_config = ConfigDict(from_attributes=True)
