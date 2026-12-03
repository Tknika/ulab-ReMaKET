"""Avisos por correo de los gateways (los revisa ``gateway-monitor-worker``).

Cada incidencia se avisa una vez y, al resolverse, se avisa de la
recuperación. El estado se guarda en el gateway (``alert_*``).

- **Sin conexión** (el gateway no envía su estado en tres heartbeats) y
  **túnel con IsardVDI caído**: al profesorado del centro y a la
  administración. Los gateways están siempre encendidos, así que cualquier
  caída es una incidencia.
- **Fallo al aplicar la configuración**: siempre, solo a la administración, una
  vez por versión fallida.
- **Cambio manual de la configuración** (detectado al comparar sus copias, ver
  ``gateway_backups``): solo a la administración, una vez por cambio.

El túnel tiene un margen tras aplicar una configuración (el primer handshake
tarda unos segundos) y no se vigila mientras el gateway no está en línea.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, selectinload

from app.models import Gateway, GatewayBackup
from app.schemas.gateway import GatewayConnection, GatewayTunnel
from app.services import gateway_config, gateway_service, notifications

logger = logging.getLogger(__name__)

#: Margen para el túnel tras aplicar una configuración.
TUNNEL_GRACE = timedelta(minutes=5)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


def _check_connection(db: Session, gateway: Gateway, now: datetime) -> None:
    online = gateway_service.connection(gateway, now) is GatewayConnection.ONLINE
    if not online and gateway.alert_offline_since is None:
        since = _aware(gateway.last_seen_at) or now
        notifications.notify_gateway(
            db, gateway, "offline", since, "Sin heartbeats desde la última señal"
        )
        gateway.alert_offline_since = since
    elif online and gateway.alert_offline_since is not None:
        notifications.notify_gateway(db, gateway, "online", _aware(gateway.alert_offline_since))
        gateway.alert_offline_since = None


def _check_tunnel(db: Session, gateway: Gateway, now: datetime) -> None:
    if gateway_service.connection(gateway, now) is not GatewayConnection.ONLINE:
        return  # sin heartbeats no se sabe; ya lo cubre el aviso de conexión
    if gateway.vpn_conf_encrypted is None:
        return  # aún no tiene Remote VPN
    applied = _aware(gateway.config_applied_at)
    if applied is not None and now - applied < TUNNEL_GRACE:
        return
    state = gateway_service.tunnel(gateway, now)
    # Sin ningún peer aunque tiene aplicada la configuración con el túnel: alguien lo ha quitado.
    lost = (
        state is GatewayTunnel.NOT_CONFIGURED
        and gateway_config.state(gateway, gateway_service.api_url()) is gateway_config.ConfigState.APPLIED
    )
    if (state is GatewayTunnel.DOWN or lost) and gateway.alert_tunnel_down_since is None:
        since = _aware(gateway.tunnel_handshake_at) or now
        notifications.notify_gateway(
            db, gateway, "tunnel_down", since, f"Sin handshake WireGuard con IsardVDI ({gateway.vpn_endpoint})"
        )
        gateway.alert_tunnel_down_since = since
    elif state is GatewayTunnel.UP and gateway.alert_tunnel_down_since is not None:
        notifications.notify_gateway(db, gateway, "tunnel_up", _aware(gateway.alert_tunnel_down_since))
        gateway.alert_tunnel_down_since = None


def _check_config(db: Session, gateway: Gateway, now: datetime) -> None:
    if not gateway.config_error or gateway.config_error == gateway.alert_config_error:
        return
    state = gateway_config.state(gateway, gateway_service.api_url())
    if state is gateway_config.ConfigState.FAILED:
        notifications.notify_gateway(
            db, gateway, "config_failed", _aware(gateway.config_error_at), gateway.config_error
        )
        gateway.alert_config_error = gateway.config_error


def _check_manual_change(db: Session, gateway: Gateway, now: datetime) -> None:
    pending = (
        db.query(GatewayBackup)
        .filter(
            GatewayBackup.gateway_id == gateway.id,
            GatewayBackup.manual_change.is_(True),
            GatewayBackup.notified_at.is_(None),
        )
        .order_by(GatewayBackup.created_at)
        .all()
    )
    for backup in pending:
        sections = ", ".join(backup.changed_sections or []) or "—"
        notifications.notify_gateway(
            db, gateway, "manual_change", _aware(backup.created_at), f"Secciones: {sections}"
        )
        backup.notified_at = now


def check_all(db: Session, now: datetime | None = None) -> None:
    """Revisa todos los gateways dados de alta y envía los avisos que toquen."""
    now = now or datetime.now(timezone.utc)
    gateways = (
        db.query(Gateway)
        .options(selectinload(Gateway.mockup))
        .filter(Gateway.secret_hash.isnot(None))
        .all()
    )
    for gateway in gateways:
        try:
            _check_connection(db, gateway, now)
            _check_tunnel(db, gateway, now)
            _check_config(db, gateway, now)
            _check_manual_change(db, gateway, now)
            db.commit()
        except Exception:  # noqa: BLE001 - un gateway no debe frenar los demás
            db.rollback()
            logger.exception("No se pudo revisar el gateway %s", gateway.name)
