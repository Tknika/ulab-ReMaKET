from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PublicTrainingCenterResponse(BaseModel):
    id: str
    name: str
    code: str
    logo_url: str | None
    website_url: str | None

    model_config = ConfigDict(from_attributes=True)


class ManagedTrainingCenterResponse(BaseModel):
    id: str
    name: str
    code: str
    description: str | None
    logo_url: str | None
    website_url: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CreateTrainingCenterRequest(BaseModel):
    name: str
    code: str
    description: str | None = None
    logo_url: str | None = None
    website_url: str | None = None

    model_config = {"extra": "forbid"}


class UpdateTrainingCenterRequest(CreateTrainingCenterRequest):
    """Mismos campos que la creación: la actualización es un reemplazo completo."""
