"""Configuración de los gateways: la que pide ReMaKET y la que aplican.

ReMaKET genera la configuración completa de cada gateway a partir de sus datos
(red local, subred publicada y la Remote VPN subida), y su versión es un
resumen del script. El heartbeat devuelve la versión deseada; si el gateway
tiene otra, descarga el script (``GET /gateways/config``), lo importa y
confirma (``POST /gateways/config/applied``). Si falla, vuelve a la versión
anterior y lo cuenta en el siguiente heartbeat (``config-error``).
"""

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import ServiceUnavailableError, ValidationError
from app.integrations import routeros
from app.integrations.routeros.config import GatewayConfig, Tunnel, render_config, version
from app.models import Gateway
from app.schemas.gateway import GatewayConfigState
from app.services import gateway_admin, gateway_vpn, mockup_network

logger = logging.getLogger(__name__)


ConfigState = GatewayConfigState


def _tunnel(gateway: Gateway) -> Tunnel | None:
    if gateway.vpn_conf_encrypted is None:
        return None
    conf = gateway_vpn.parse_conf(gateway_vpn.decrypt(gateway.vpn_conf_encrypted))
    host, _, port = conf.endpoint.rpartition(":")
    return Tunnel(
        address=conf.address,
        private_key=conf.private_key,
        peer_public_key=conf.peer_public_key,
        endpoint_host=host,
        endpoint_port=int(port),
        allowed_ips=conf.allowed_ips,
        mtu=conf.mtu,
        keepalive=conf.keepalive,
    )


def management_networks() -> tuple[str, ...]:
    """Redes de ``GATEWAY_MANAGEMENT_NETWORKS`` (desde ellas se gestiona por ether1)."""
    return tuple(n.strip() for n in settings.gateway_management_networks.split(",") if n.strip())


def render(gateway: Gateway, api_url: str) -> str:
    """Script de configuración del gateway (lleva su clave privada WireGuard)."""
    net = mockup_network.for_gateway(gateway)
    try:
        return render_config(
            GatewayConfig(
                agent_source=routeros.agent_source(api_url=api_url),
                lan_interface=gateway.lan_interface,
                router_ip=net.router_ip,
                local_subnet=net.subnet,
                dhcp_range=(net.dhcp_start, net.dhcp_end) if net.dhcp_enabled else None,
                published_subnet=gateway.published_subnet,
                tunnel=_tunnel(gateway),
                admin_password=gateway_admin.password(gateway),
                management_networks=management_networks(),
            )
        )
    except (ValueError, ValidationError) as exc:
        raise ServiceUnavailableError(f"No se puede generar la configuración del gateway: {exc}") from None


def desired_version(gateway: Gateway, api_url: str) -> str | None:
    """Versión que debe tener el gateway, o ``None`` si no se puede generar."""
    try:
        return version(render(gateway, api_url))
    except ServiceUnavailableError as exc:
        logger.warning("Gateway %s: %s", gateway.name, exc.detail)
        return None


def state(gateway: Gateway, api_url: str) -> ConfigState:
    wanted = desired_version(gateway, api_url)
    if wanted is None:
        return ConfigState.UNAVAILABLE
    if gateway.config_applied == wanted:
        return ConfigState.APPLIED
    if gateway.config_error and gateway.config_error.startswith(f"{wanted}:"):
        return ConfigState.FAILED
    return ConfigState.PENDING


def record_applied(db: Session, gateway: Gateway, applied: str) -> None:
    """El gateway confirma que ha aplicado una versión (y sigue hablando con ReMaKET)."""
    now = datetime.now(timezone.utc)
    if gateway.config_applied != applied:
        gateway.config_applied = applied
        gateway.config_applied_at = now
    # Un fallo anterior queda superado por una versión aplicada con éxito.
    gateway.config_error = None
    gateway.config_error_at = None
    db.commit()


def record_report(gateway: Gateway, applied: str, error: str) -> None:
    """Lo que cuenta el heartbeat sobre la configuración; sin ``commit``."""
    now = datetime.now(timezone.utc)
    if applied and applied != gateway.config_applied:
        gateway.config_applied = applied
        gateway.config_applied_at = now
    elif not applied and gateway.config_applied is not None:
        # Sin configuración aplicada (p. ej. tras repetir el alta, que la borra): lo que
        # recordaba ReMaKET ya no vale, y podría ocultar el fallo de la versión deseada.
        gateway.config_applied = None
        gateway.config_applied_at = None
    if error:
        gateway.config_error = error[:500]
        gateway.config_error_at = now
