"""Acciones remotas de la administración sobre un gateway.

ReMaKET nunca entra en el gateway: la acción queda a la espera en la base de
datos y viaja en la respuesta del siguiente heartbeat, que la entrega una sola
vez. Si esa respuesta se pierde, la acción no se ejecuta (y no se repite sola):
la administración ve que no ha surtido efecto y la vuelve a pedir.

- ``reboot``: el gateway se reinicia.
- ``retry-config``: el gateway olvida que la versión deseada falló y la vuelve
  a aplicar (con su vuelta atrás si falla de nuevo).
- ``send-log``: el gateway envía las últimas líneas de su registro
  (``POST /gateways/log``), sin las que contengan su secreto.
- ``backup``: el gateway envía su ``/export`` (``POST /gateways/backup``). Además
  de pedirla la administración, ReMaKET la pide sola (ver ``gateway_backups``).
"""

from datetime import datetime, timezone

from app.exceptions import ConflictError
from app.models import Gateway, User
from app.schemas.gateway import GatewayAction, GatewayLogLine


#: Lo que se guarda de cada línea del registro.
MAX_MESSAGE = 300
REDACTED = "[secreto]"


def request(gateway: Gateway, action: GatewayAction, admin: User, *, config_failed: bool) -> None:
    """Deja la acción a la espera del siguiente heartbeat (sustituye a la anterior); sin ``commit``."""
    if gateway.secret_hash is None:
        raise ConflictError("El gateway aún no se ha dado de alta")
    if action is GatewayAction.RETRY_CONFIG and not config_failed:
        raise ConflictError("La configuración del gateway no ha fallado: no hay nada que reintentar")
    gateway.pending_action = action.value
    gateway.pending_action_at = datetime.now(timezone.utc)
    gateway.pending_action_by_id = admin.id


def cancel(gateway: Gateway) -> None:
    gateway.pending_action = None
    gateway.pending_action_at = None
    gateway.pending_action_by_id = None


def take(gateway: Gateway, now: datetime) -> GatewayAction | None:
    """La acción que se entrega en esta respuesta del heartbeat; sin ``commit``."""
    if gateway.pending_action is None:
        return None
    action = GatewayAction(gateway.pending_action)
    cancel(gateway)
    gateway.last_action = action.value
    gateway.last_action_at = now
    if action is GatewayAction.RETRY_CONFIG:
        # Hasta que informe de nuevo, la versión deseada vuelve a estar pendiente.
        gateway.config_error = None
        gateway.config_error_at = None
    if action is GatewayAction.BACKUP:
        gateway.backup_requested_at = now
    return action


def record_log(gateway: Gateway, lines: list[GatewayLogLine], secret: str, now: datetime) -> None:
    """Guarda el registro que envía el gateway; sin ``commit``.

    El agente ya descarta las líneas con su secreto (RouterOS registra el código
    de los scripts al crearlos, y el alta guarda el secreto en uno); aquí se
    tacha por si acaso.
    """
    def clean(text: str, limit: int) -> str:
        return (text.replace(secret, REDACTED) if secret else text)[:limit]

    gateway.log_lines = [
        {"time": clean(line.time, 32), "topics": [clean(t, 32) for t in line.topics],
         "message": clean(line.message, MAX_MESSAGE)}
        for line in lines
    ]
    gateway.log_received_at = now
