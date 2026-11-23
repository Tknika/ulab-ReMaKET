from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import LinkedAccountStatus


class LinkedAccountResponse(BaseModel):
    """Cuenta del usuario en un sistema externo, tal como se muestra en el perfil."""

    provider: str
    status: LinkedAccountStatus
    username: str | None
    login_url: str | None
    # Hay una contraseña en cola que el worker aún no ha aplicado.
    syncing: bool
    last_synced_at: datetime | None


class SyncLinkedAccountRequest(BaseModel):
    """Contraseña de Remaket, para sincronizarla con la cuenta vinculada."""

    password: str = Field(min_length=1, max_length=256)

    model_config = {"extra": "forbid"}
