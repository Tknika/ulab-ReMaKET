"""Validadores y tipos compartidos entre schemas.

Centraliza la política de email/contraseña y la validación de ventanas
horarias para que no existan copias divergentes entre módulos.
"""

import re
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator, BaseModel

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
_PASSWORD_RE = re.compile(
    r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^\w\s]).{8,}$'
)

MIN_SLOT_DURATION = timedelta(minutes=30)


def validate_email(v: str) -> str:
    v = v.strip().lower()
    if not _EMAIL_RE.match(v):
        raise ValueError("Invalid email address format")
    return v


def validate_password(v: str) -> str:
    if not _PASSWORD_RE.match(v):
        raise ValueError(
            "Password must be at least 8 characters and include uppercase, "
            "lowercase, a number and a special character"
        )
    return v


def validate_slot_window(
    starts_at: datetime,
    ends_at: datetime,
    *,
    end_before_start_message: str = "La hora de fin debe ser posterior a la de inicio",
    too_short_message: str = "La reserva debe tener una duración mínima de 30 minutos",
) -> None:
    """Valida que una ventana horaria sea coherente y dure al menos 30 minutos."""
    if ends_at <= starts_at:
        raise ValueError(end_before_start_message)
    if (ends_at - starts_at) < MIN_SLOT_DURATION:
        raise ValueError(too_short_message)


LooseEmail = Annotated[str, AfterValidator(validate_email)]
StrongPassword = Annotated[str, AfterValidator(validate_password)]


# ── Cancelaciones ─────────────────────────────────────────────────────────────


class CancellationRequest(BaseModel):
    """Base de las peticiones de cancelación con motivo.

    La usan tanto las cancelaciones de reservas como las de huecos, para que
    el campo `reason` y la política de campos extra vivan en un solo sitio.
    """

    reason: str

    model_config = {"extra": "forbid"}


# ── Paginación ────────────────────────────────────────────────────────────────

MAX_PAGE_SIZE = 200


class PageParams(BaseModel):
    """Parámetros de paginación opcionales.

    `limit=None` (por defecto) significa "sin límite", de modo que añadir
    paginación a un endpoint no cambia su comportamiento salvo que el cliente
    envíe el parámetro explícitamente.
    """

    limit: int | None = None
    offset: int = 0

    model_config = {"extra": "forbid"}

    @property
    def is_active(self) -> bool:
        return self.limit is not None or self.offset > 0

    def apply(self, items: list) -> list:
        """Aplica la paginación a una lista ya materializada."""
        if self.limit is None:
            return items[self.offset:] if self.offset else items
        return items[self.offset:self.offset + self.limit]
