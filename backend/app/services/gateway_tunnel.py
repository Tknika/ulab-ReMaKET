"""Diagnóstico del túnel de un gateway con IsardVDI.

Que un gateway en línea no tenga túnel casi nunca quiere decir que IsardVDI no
funcione: lo normal es que la red del centro no le deje llegar al endpoint de la
Remote VPN. Para orientar a la administración se cruzan tres fuentes:

- lo que comprueba el agente del gateway en cada heartbeat: si resuelve el nombre
  del endpoint y si su IP le responde al ping (``record``);
- cuándo funcionó por última vez con esta Remote VPN y desde qué IP de la red del
  centro;
- los demás gateways con el mismo endpoint: si ninguno tiene túnel, el fallo
  apunta a IsardVDI; si alguno lo tiene, a la red de este.

El agente no puede comprobar UDP (es lo que usa WireGuard), así que el resultado
es la causa *probable*, con las pruebas para que la administración lo confirme.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.models import Gateway
from app.schemas.gateway import GatewayTunnelDiagnosis, TunnelCause, WireguardPeerReport


@dataclass(frozen=True)
class Peer:
    """Otro gateway en línea con el mismo endpoint: si tiene túnel y si el endpoint le responde."""

    up: bool
    ping_ok: bool | None


def record(gateway: Gateway, peers: Iterable[WireguardPeerReport]) -> None:
    """Guarda lo que el agente ha comprobado del endpoint (nada si su agente no lo comprueba)."""
    probe = next((p for p in peers if p.resolved is not None), None)
    if probe is None:
        gateway.tunnel_dns_ok = gateway.tunnel_endpoint_ip = gateway.tunnel_ping_ok = None
        return
    gateway.tunnel_dns_ok = bool(probe.resolved)
    gateway.tunnel_endpoint_ip = probe.resolved or None
    gateway.tunnel_ping_ok = probe.ping if probe.resolved else None


def record_up(gateway: Gateway, up: bool) -> None:
    """Recuerda cuándo funcionó por última vez el túnel con esta Remote VPN y desde qué IP.

    El último handshake vale aunque el túnel esté caído (p. ej. justo tras cambiar de
    red), salvo si es anterior a la Remote VPN actual: sería de la anterior.
    """
    handshake = gateway.tunnel_handshake_at
    configured = gateway.vpn_configured_at
    if handshake is None or (configured is not None and handshake < configured):
        return
    if gateway.tunnel_last_up_at is None or handshake > gateway.tunnel_last_up_at:
        gateway.tunnel_last_up_at = handshake
    if up:
        gateway.tunnel_last_up_wan = gateway.wan_address


def forget(gateway: Gateway) -> None:
    """Remote VPN nueva (o ninguna): lo que se sabía del túnel era de la anterior."""
    gateway.tunnel_last_up_at = None
    gateway.tunnel_last_up_wan = None


def _cause(gateway: Gateway, others: list[Peer]) -> TunnelCause:
    if gateway.tunnel_dns_ok is False:
        return TunnelCause.DNS
    if others and not any(p.up for p in others):
        return TunnelCause.ISARD_VPN
    # Hay quien recibe respuesta al ping: IsardVDI lo contesta y a este no le llega.
    if gateway.tunnel_ping_ok is False and any(p.ping_ok for p in others):
        return TunnelCause.UNREACHABLE
    before, now = gateway.tunnel_last_up_wan, gateway.wan_address
    if before and now and before != now:
        return TunnelCause.NETWORK_CHANGED
    # Llega a IsardVDI y su VPN funciona para otros: no le deja pasar el puerto UDP (o su Remote VPN no vale).
    if gateway.tunnel_ping_ok and any(p.up for p in others):
        return TunnelCause.PORT_BLOCKED
    if gateway.tunnel_last_up_at is None:
        return TunnelCause.NEVER_CONNECTED
    return TunnelCause.LOST


def diagnose(gateway: Gateway, others: Iterable[Peer]) -> GatewayTunnelDiagnosis:
    """Causa probable de que el túnel esté caído; ``others``: el resto de gateways con su endpoint."""
    others = list(others)
    return GatewayTunnelDiagnosis(
        cause=_cause(gateway, others),
        endpoint=gateway.vpn_endpoint,
        dns_ok=gateway.tunnel_dns_ok,
        endpoint_ip=gateway.tunnel_endpoint_ip,
        ping_ok=gateway.tunnel_ping_ok,
        last_up_at=gateway.tunnel_last_up_at,
        last_up_wan=gateway.tunnel_last_up_wan,
        others_up=sum(1 for p in others if p.up),
        others_down=sum(1 for p in others if not p.up),
        others_ping_ok=any(p.ping_ok for p in others),
    )


def same_endpoint(gateway: Gateway, candidates: Iterable[Gateway]) -> list[Gateway]:
    """Los otros gateways conectados al mismo endpoint de IsardVDI."""
    if not gateway.vpn_endpoint:
        return []
    return [g for g in candidates if g.id != gateway.id and g.vpn_endpoint == gateway.vpn_endpoint]
