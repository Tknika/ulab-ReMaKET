"""Custodia de la contraseña del usuario ``admin`` de cada gateway.

Tras el alta, nadie del centro conoce la contraseña del gateway (es lo que se
busca: nadie puede cambiar su configuración a mano), pero sin ella nadie
podría entrar en él in situ. Por eso ReMaKET la genera, la guarda cifrada con
``GATEWAY_SECRETS_KEY`` y la aplica con la configuración del gateway (que la
fija en el usuario ``admin``). Solo la administración puede consultarla, y cada
consulta queda registrada (quién y cuándo) además de en el log de la API.

Rotarla genera otra: la configuración cambia y el gateway la aplica en el
siguiente heartbeat. La anterior se conserva hasta que el gateway **informa en
un heartbeat** de que tiene la configuración con la nueva: si está sin conexión
o la configuración falla y vuelve atrás, sigue siendo la que funciona. (La
confirmación de la aplicación no basta: si su respuesta se pierde, el gateway
vuelve atrás.) Mientras tanto no se puede rotar otra vez, para no perderla.
"""

import logging
import secrets
import string
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ServiceUnavailableError
from app.models import Gateway, User
from app.services import gateway_secrets

logger = logging.getLogger("remaket.gateways")

#: Sin comillas, $ ni otros caracteres especiales de RouterOS.
_ALPHABET = string.ascii_letters + string.digits
_LENGTH = 24


def _generate() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))


def ensure_password(gateway: Gateway) -> bool:
    """Genera la contraseña si aún no la tiene; sin ``commit``. ¿La ha generado?"""
    if gateway.admin_password_encrypted is not None or not gateway_secrets.configured():
        return False
    gateway.admin_password_encrypted = gateway_secrets.encrypt(_generate())
    gateway.admin_password_set_at = datetime.now(timezone.utc)
    return True


def password(gateway: Gateway) -> str | None:
    """La contraseña en claro (para la configuración del gateway)."""
    if gateway.admin_password_encrypted is None:
        return None
    return gateway_secrets.decrypt(gateway.admin_password_encrypted)


def previous_password(gateway: Gateway) -> str | None:
    """La anterior, si el gateway aún puede tenerla."""
    if gateway.admin_password_previous_encrypted is None:
        return None
    try:
        return gateway_secrets.decrypt(gateway.admin_password_previous_encrypted)
    except ServiceUnavailableError:
        return None  # se cifró con otra GATEWAY_SECRETS_KEY: ya no se puede recuperar


def confirm(gateway: Gateway) -> None:
    """El gateway informa de que tiene la configuración con esta contraseña; sin ``commit``."""
    if gateway.admin_password_encrypted is None or gateway.admin_password_confirmed_at is not None:
        return
    gateway.admin_password_confirmed_at = datetime.now(timezone.utc)
    gateway.admin_password_previous_encrypted = None


def _readable(gateway: Gateway) -> bool:
    try:
        return password(gateway) is not None
    except ServiceUnavailableError:
        return False


def reveal(db: Session, gateway: Gateway, admin: User) -> str | None:
    """Contraseña para la administración; deja constancia de la consulta."""
    value = password(gateway)
    if value is None:
        return None
    gateway.admin_password_revealed_at = datetime.now(timezone.utc)
    gateway.admin_password_revealed_by_id = admin.id
    db.commit()
    logger.warning(
        "Contraseña del gateway %s consultada por %s (%s)", gateway.name, admin.email, admin.id
    )
    return value


def rotate(db: Session, gateway: Gateway, admin: User) -> None:
    # Si la actual no se puede descifrar (se perdió la clave), rotar es la salida.
    if gateway.admin_password_confirmed_at is None and _readable(gateway):
        raise ConflictError(
            "El gateway aún no ha confirmado la contraseña actual: espera a que aplique su configuración"
        )
    new = gateway_secrets.encrypt(_generate())
    gateway.admin_password_previous_encrypted = gateway.admin_password_encrypted
    gateway.admin_password_encrypted = new
    gateway.admin_password_set_at = datetime.now(timezone.utc)
    gateway.admin_password_confirmed_at = None
    db.commit()
    logger.warning("Contraseña del gateway %s rotada por %s (%s)", gateway.name, admin.email, admin.id)
