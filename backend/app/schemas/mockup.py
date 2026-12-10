from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import Language, MaterialType
from app.schemas.availability_slot import AllowedCenterResponse
from app.schemas.gateway import GatewayStatusResponse


class MockupImageResponse(BaseModel):
    id: str
    url: str
    alt_text: str | None
    position: int

    model_config = ConfigDict(from_attributes=True)


class MockupImageInput(BaseModel):
    url: str
    alt_text: str | None = None
    position: int = 0

    model_config = {"extra": "forbid"}


# ── Mockup translation schemas ────────────────────────────────────────────────

class MockupTranslationResponse(BaseModel):
    id: str
    language: Language
    name: str
    short_description: str
    description: str

    model_config = ConfigDict(from_attributes=True)


class MockupTranslationInput(BaseModel):
    language: Language
    name: str
    short_description: str
    description: str

    model_config = {"extra": "forbid"}


# ── Translation schemas ────────────────────────────────────────────────────────

class MaterialTranslationResponse(BaseModel):
    id: str
    language: Language
    title: str
    description: str | None
    type: MaterialType = Field(validation_alias="resource_type")
    url: str

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class MaterialTranslationInput(BaseModel):
    language: Language
    title: str
    description: str | None = None
    type: MaterialType
    url: str

    model_config = {"extra": "forbid"}


class DocumentTranslationResponse(BaseModel):
    id: str
    language: Language
    title: str
    description: str
    pdf_url: str

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def _coerce_description(cls, data):
        # La columna unificada admite NULL, pero el contrato de documentos exige texto.
        if hasattr(data, "description") and data.description is None:
            values = {k: getattr(data, k) for k in ("id", "language", "title", "pdf_url")}
            values["description"] = ""
            return values
        return data


class DocumentTranslationInput(BaseModel):
    language: Language
    title: str
    description: str
    pdf_url: str

    model_config = {"extra": "forbid"}


# ── Resource schemas ───────────────────────────────────────────────────────────

class PublicMaterialResponse(BaseModel):
    id: str
    translations: list[MaterialTranslationResponse]

    model_config = ConfigDict(from_attributes=True)


class MaterialInput(BaseModel):
    translations: list[MaterialTranslationInput]

    model_config = {"extra": "forbid"}


class DocumentItemResponse(BaseModel):
    id: str
    translations: list[DocumentTranslationResponse]

    model_config = ConfigDict(from_attributes=True)


class DocumentInput(BaseModel):
    translations: list[DocumentTranslationInput]

    model_config = {"extra": "forbid"}


# Los recursos docentes (teaching_resources) tienen exactamente la misma forma
# que los documentos (prácticas/ejemplos): se reutilizan los mismos schemas.
TeacherResourceResponse = DocumentItemResponse
TeacherResourceInput = DocumentInput


class TeacherMockupResources(BaseModel):
    """Returned to authenticated teachers: public detail + restricted teaching_resources."""

    teaching_resources: list[TeacherResourceResponse]

    model_config = ConfigDict(from_attributes=True)


class PublicAvailabilitySlotResponse(BaseModel):
    id: str
    starts_at: datetime
    ends_at: datetime
    capacity: int
    is_cancelled: bool
    reservations_count: int
    allowed_centers: list[AllowedCenterResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ManagedAvailabilitySlotResponse(PublicAvailabilitySlotResponse):
    """Hueco visto por el profesor: añade recurrencia y motivo de cancelación."""

    recurrence_group: str | None
    cancellation_reason: str | None


class PublicMockupListItem(BaseModel):
    id: str
    slug: str
    translations: list[MockupTranslationResponse]
    training_center_name: str
    image_url: str | None

    model_config = ConfigDict(from_attributes=True)


class PublicMockupDetail(BaseModel):
    id: str
    slug: str
    translations: list[MockupTranslationResponse]
    training_center_name: str
    images: list[MockupImageResponse]
    materials: list[PublicMaterialResponse]
    practices: list[DocumentItemResponse]
    examples: list[DocumentItemResponse]
    availability_slots: list[PublicAvailabilitySlotResponse]

    model_config = ConfigDict(from_attributes=True)


class MockupDeviceInput(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    ip: str = Field(min_length=7, max_length=15)

    model_config = {"extra": "forbid"}


class MockupNetworkInput(BaseModel):
    """Red local de la maqueta, que aplica su gateway (por defecto, la de fábrica)."""

    subnet: str = Field(default="192.168.88.0/24", max_length=18)
    router_ip: str = Field(default="192.168.88.1", max_length=15)
    dhcp_enabled: bool = True
    dhcp_start: str = Field(default="192.168.88.100", max_length=15)
    dhcp_end: str = Field(default="192.168.88.199", max_length=15)
    devices: list[MockupDeviceInput] = Field(default_factory=list, max_length=50)

    model_config = {"extra": "forbid"}


class MockupDeviceResponse(BaseModel):
    name: str
    ip: str
    # Cómo se ve desde las máquinas de IsardVDI (nulo si la maqueta no tiene gateway).
    published_ip: str | None
    # ¿Responde al ping del gateway? (nulo: sin datos recientes).
    reachable: bool | None = None


class MockupNetworkResponse(BaseModel):
    subnet: str
    router_ip: str
    dhcp_enabled: bool
    dhcp_start: str
    dhcp_end: str
    devices: list[MockupDeviceResponse]
    # Subred que ven las máquinas de IsardVDI (la del gateway asignado).
    published_subnet: str | None


class ManagedMockupSummary(BaseModel):
    id: str
    slug: str
    translations: list[MockupTranslationResponse]
    is_published: bool
    training_center_name: str
    image_url: str | None
    reservations_count: int
    created_at: datetime
    # Gateway que conecta la maqueta con IsardVDI (nulo si no tiene).
    gateway: GatewayStatusResponse | None = None

    model_config = ConfigDict(from_attributes=True)


class ManagedMockupDetail(BaseModel):
    id: str
    slug: str
    translations: list[MockupTranslationResponse]
    isard_template_id: str | None
    isard_template_name: str | None
    is_published: bool
    training_center_id: str
    training_center_name: str
    images: list[MockupImageResponse]
    materials: list[PublicMaterialResponse]
    practices: list[DocumentItemResponse]
    examples: list[DocumentItemResponse]
    teaching_resources: list[TeacherResourceResponse]
    availability_slots: list[ManagedAvailabilitySlotResponse]
    created_at: datetime
    gateway: GatewayStatusResponse | None = None
    network: MockupNetworkResponse

    model_config = ConfigDict(from_attributes=True)


class ManagedMockupInput(BaseModel):
    translations: list[MockupTranslationInput]
    isard_template_id: str | None = Field(default=None, max_length=255)
    # Gateway del centro que conecta la maqueta con IsardVDI (nulo: ninguno).
    gateway_id: str | None = Field(default=None, max_length=64)
    network: MockupNetworkInput = Field(default_factory=MockupNetworkInput)
    is_published: bool = False
    images: list[MockupImageInput] = []
    materials: list[MaterialInput] = []
    practices: list[DocumentInput] = []
    examples: list[DocumentInput] = []
    teaching_resources: list[TeacherResourceInput] = []

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _normalize_template(self) -> "ManagedMockupInput":
        self.isard_template_id = (self.isard_template_id or "").strip() or None
        return self


class AdminMockupSummary(BaseModel):
    id: str
    slug: str
    name: str
    is_published: bool
    training_center_name: str
    teacher_name: str
    reservations_count: int
    slots_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReservationByMockupRow(BaseModel):
    mockup_id: str
    mockup_name: str
    training_center_name: str
    reservation_count: int
    slot_count: int


class ReservationByCenterRow(BaseModel):
    center_id: str
    center_name: str
    reservation_count: int


class AdminStatisticsResponse(BaseModel):
    total_mockups: int
    total_reservations: int
    total_slots: int
    confirmed_reservations: int
    cancelled_reservations: int
    reservations_by_mockup: list[ReservationByMockupRow]
    reservations_by_center: list[ReservationByCenterRow]
