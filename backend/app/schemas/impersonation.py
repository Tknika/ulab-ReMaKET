from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import Role


class ImpersonationSessionResponse(BaseModel):
    """Una suplantación del historial.

    Email y rol de las dos partes tal como eran al empezar; los ids son None
    si la cuenta se ha borrado después. ``ended_at`` es None si no se volvió a
    la sesión propia: el token dejó (o dejará) de valer en ``expires_at``.
    """

    id: str
    actor_id: str | None
    actor_email: str
    actor_role: Role
    user_id: str | None
    user_email: str
    user_role: Role
    read_only: bool
    started_at: datetime
    expires_at: datetime
    ended_at: datetime | None
    #: Peticiones hechas con el token.
    request_count: int
    last_request_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class ImpersonationPage(BaseModel):
    """Una página del historial, de la más reciente a la más antigua."""

    items: list[ImpersonationSessionResponse]
    #: Suplantaciones que cumplen el filtro, en todas las páginas.
    total: int
    limit: int
    offset: int
    #: Días que se conservan (``IMPERSONATION_RETENTION_DAYS``).
    retention_days: int


class ImpersonationRequestResponse(BaseModel):
    """Una petición hecha durante una suplantación (solo método y ruta)."""

    at: datetime
    method: str
    path: str

    model_config = ConfigDict(from_attributes=True)
