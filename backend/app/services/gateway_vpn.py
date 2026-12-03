"""Conexión de los gateways con IsardVDI (Remote VPN).

En IsardVDI solo un admin de la plataforma puede crear Remote VPN, y la cuenta
del worker es Manager de la categoría de ReMaKET. Por eso el reparto es:

- **ReMaKET** asigna a cada gateway una **subred publicada** única (de
  ``GATEWAY_PUBLISHED_POOL``), la que IsardVDI enrutará hacia él. No cambia
  nunca: la red local de la maqueta se traduce a ella en el gateway (NAT 1:1).
- **El ``isard-worker``** crea un **grupo de IsardVDI por gateway** y mete en él,
  como grupo secundario, al usuario de IsardVDI de la maqueta asignada (dueño de
  las máquinas de sus reservas). Al reasignar el gateway, cambia el miembro.
- **Un admin de IsardVDI**, una sola vez por gateway, crea la Remote VPN con
  esa subred, la comparte con ese grupo y sube su ``.conf`` a ReMaKET, que lo
  valida y lo guarda cifrado (lleva la clave privada WireGuard del gateway).
"""

import base64
import binascii
import configparser
import ipaddress
from dataclasses import dataclass
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import ConflictError, ServiceUnavailableError, ValidationError
from app.models import Gateway

#: Tamaño máximo del .conf que se acepta (uno real ocupa unos 300 bytes).
MAX_CONF_BYTES = 4096


# ── Nombres en IsardVDI ───────────────────────────────────────────────────────


def isard_group_gid(gateway_id: str) -> str:
    """``external_gid`` del grupo de IsardVDI del gateway."""
    return f"gateway:{gateway_id}"


def isard_group_name(gateway: Gateway) -> str:
    return f"Gateway {gateway.name}"


def isard_vpn_name(gateway: Gateway) -> str:
    """Nombre que se pide dar a la Remote VPN en IsardVDI."""
    return f"remaket-{gateway.name}"


def expected_member(gateway: Gateway) -> str | None:
    """Usuario de IsardVDI que debe estar en el grupo del gateway."""
    return gateway.mockup.isard_user_id if gateway.mockup is not None else None


def isard_synced(gateway: Gateway) -> bool:
    """¿El worker ha dejado el grupo del gateway como debe estar?"""
    return gateway.isard_group_id is not None and gateway.isard_member_id == expected_member(gateway)


# ── Subred publicada ──────────────────────────────────────────────────────────


def _pool() -> tuple[ipaddress.IPv4Network, int]:
    pool = ipaddress.IPv4Network(settings.gateway_published_pool, strict=True)
    prefix = settings.gateway_published_prefix
    if not pool.prefixlen <= prefix <= 30:
        raise ValueError("GATEWAY_PUBLISHED_PREFIX no cabe en GATEWAY_PUBLISHED_POOL")
    return pool, prefix


def ensure_published_subnet(db: Session, gateway: Gateway) -> str:
    """Asigna al gateway la primera subred libre del pool (si no la tiene); sin ``commit``."""
    if gateway.published_subnet:
        return gateway.published_subnet
    pool, prefix = _pool()
    taken = {
        s for (s,) in db.query(Gateway.published_subnet).filter(Gateway.published_subnet.isnot(None))
    }
    for subnet in pool.subnets(new_prefix=prefix):
        if str(subnet) not in taken:
            gateway.published_subnet = str(subnet)
            return gateway.published_subnet
    raise ConflictError("No quedan subredes libres en GATEWAY_PUBLISHED_POOL")


def commit_with_subnet(db: Session, gateway: Gateway, attempts: int = 3) -> None:
    """``commit`` que reintenta con otra subred si otra petición se llevó la misma."""
    for attempt in range(attempts):
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if attempt == attempts - 1:
                raise
            gateway.published_subnet = None
            ensure_published_subnet(db, gateway)


# ── .conf de la Remote VPN ────────────────────────────────────────────────────


@dataclass(frozen=True)
class VpnConf:
    address: str  # IP /32 que IsardVDI asigna al gateway
    private_key: str
    peer_public_key: str
    endpoint: str  # host:puerto del servidor WireGuard de IsardVDI
    allowed_ips: tuple[str, ...]
    mtu: int | None
    keepalive: int | None


def _wg_key(value: str, what: str) -> str:
    value = value.strip()
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) != 32:
        raise ValidationError(f"El .conf no tiene una {what} WireGuard válida")
    return value


def parse_conf(text: str) -> VpnConf:
    """Valida el .conf que descarga IsardVDI para una Remote VPN."""
    if len(text.encode()) > MAX_CONF_BYTES:
        raise ValidationError("El .conf es demasiado grande")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str  # las claves de WireGuard distinguen mayúsculas
    try:
        parser.read_string(text)
    except configparser.Error:
        raise ValidationError("El fichero no es un .conf de WireGuard") from None
    if not parser.has_section("Interface") or not parser.has_section("Peer"):
        raise ValidationError("El .conf debe tener las secciones [Interface] y [Peer]")
    iface, peer = parser["Interface"], parser["Peer"]

    try:
        address = ipaddress.IPv4Interface(iface.get("Address", "").strip())
    except ValueError:
        raise ValidationError("El .conf no tiene una dirección (Address) IPv4 válida") from None
    if address.network.prefixlen != 32:
        raise ValidationError("La dirección (Address) de una Remote VPN es una IP /32")

    endpoint = peer.get("Endpoint", "").strip()
    host, _, port = endpoint.rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise ValidationError("El .conf no tiene un Endpoint válido (host:puerto)")

    allowed = tuple(a.strip() for a in peer.get("AllowedIPs", "").split(",") if a.strip())
    try:
        for net in allowed:
            ipaddress.IPv4Network(net, strict=False)
    except ValueError:
        raise ValidationError("El .conf tiene AllowedIPs no válidas") from None
    if not allowed:
        raise ValidationError("El .conf no tiene AllowedIPs")

    def _int(section, key: str) -> int | None:
        value = section.get(key, "").strip()
        if not value:
            return None
        if not value.isdigit():
            raise ValidationError(f"El .conf tiene un {key} no válido")
        return int(value)

    return VpnConf(
        address=str(address.ip),
        private_key=_wg_key(iface.get("PrivateKey", ""), "clave privada"),
        peer_public_key=_wg_key(peer.get("PublicKey", ""), "clave pública del servidor"),
        endpoint=endpoint,
        allowed_ips=allowed,
        mtu=_int(iface, "MTU"),
        keepalive=_int(peer, "PersistentKeepalive"),
    )


# ── Cifrado ───────────────────────────────────────────────────────────────────


def _fernet() -> Fernet:
    if not settings.gateway_secrets_key:
        raise ServiceUnavailableError(
            "Falta GATEWAY_SECRETS_KEY: sin ella no se pueden guardar los secretos de los gateways"
        )
    try:
        return Fernet(settings.gateway_secrets_key.encode())
    except (ValueError, TypeError):
        raise ServiceUnavailableError("GATEWAY_SECRETS_KEY no es una clave Fernet válida") from None


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ServiceUnavailableError(
            "No se puede descifrar: GATEWAY_SECRETS_KEY no es la clave con la que se cifró"
        ) from None


def store_conf(db: Session, gateway: Gateway, text: str) -> VpnConf:
    """Valida y guarda (cifrado) el .conf de la Remote VPN del gateway; sin ``commit``."""
    conf = parse_conf(text)
    clash = (
        db.query(Gateway.name)
        .filter(Gateway.vpn_address == conf.address, Gateway.id != gateway.id)
        .first()
    )
    if clash is not None:
        raise ConflictError(f"Ese .conf ya es la Remote VPN del gateway «{clash[0]}»")
    gateway.vpn_conf_encrypted = encrypt(text.strip() + "\n")
    gateway.vpn_address = conf.address
    gateway.vpn_endpoint = conf.endpoint
    gateway.vpn_configured_at = datetime.now(timezone.utc)
    return conf


def clear_conf(gateway: Gateway) -> None:
    gateway.vpn_conf_encrypted = None
    gateway.vpn_address = None
    gateway.vpn_endpoint = None
    gateway.vpn_configured_at = None
