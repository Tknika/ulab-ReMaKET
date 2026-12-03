"""Red local de las maquetas: la que define el profesorado y aplica su gateway.

La red es de la maqueta física (sus equipos tienen IP fija), no del gateway:
si un gateway cambia de maqueta, aplica la red de la nueva. Un gateway sin
maqueta aplica la red por defecto, la de fábrica de MikroTik.

Las máquinas de IsardVDI no ven la red local sino la **subred publicada** del
gateway, que el gateway traduce 1:1: el equipo ``192.168.0.10`` se ve como
``10.3.5.10`` si la publicada es ``10.3.5.0/24``. Por eso las dos tienen que
tener el mismo tamaño, y la local no puede solaparse con las redes de IsardVDI
(``GATEWAY_ISARD_NETWORK``) ni con la del centro en la que está el gateway (su
IP en ``ether1``), porque el gateway no sabría por dónde enrutar.
"""

import ipaddress
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import ValidationError
from app.models import Gateway, Mockup, MockupDevice

MAX_DEVICES = 50


@dataclass(frozen=True)
class Device:
    name: str
    ip: str


@dataclass(frozen=True)
class Network:
    subnet: str = "192.168.88.0/24"
    router_ip: str = "192.168.88.1"
    dhcp_enabled: bool = True
    dhcp_start: str = "192.168.88.100"
    dhcp_end: str = "192.168.88.199"
    devices: tuple[Device, ...] = field(default_factory=tuple)


DEFAULT = Network()


def of_mockup(mockup: Mockup) -> Network:
    return Network(
        subnet=mockup.lan_subnet,
        router_ip=mockup.lan_router_ip,
        dhcp_enabled=mockup.lan_dhcp_enabled,
        dhcp_start=mockup.lan_dhcp_start,
        dhcp_end=mockup.lan_dhcp_end,
        devices=tuple(Device(d.name, d.ip) for d in mockup.devices),
    )


def for_gateway(gateway: Gateway) -> Network:
    return of_mockup(gateway.mockup) if gateway.mockup is not None else DEFAULT


def published_ip(ip: str, local_subnet: str, published_subnet: str | None) -> str | None:
    """Cómo se ve ``ip`` desde IsardVDI (misma posición en la subred publicada)."""
    if not published_subnet:
        return None
    local = ipaddress.IPv4Network(local_subnet)
    published = ipaddress.IPv4Network(published_subnet)
    if local.prefixlen != published.prefixlen:
        return None
    offset = int(ipaddress.IPv4Address(ip)) - int(local.network_address)
    return str(ipaddress.IPv4Address(int(published.network_address) + offset))


# ── Validación ────────────────────────────────────────────────────────────────


def _address(value: str, what: str, subnet: ipaddress.IPv4Network) -> ipaddress.IPv4Address:
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ValueError:
        raise ValidationError(f"{what}: «{value}» no es una dirección IPv4 válida") from None
    if address not in subnet:
        raise ValidationError(f"{what} ({address}) no está en la subred {subnet}")
    if address in (subnet.network_address, subnet.broadcast_address):
        raise ValidationError(f"{what} ({address}) no puede ser la dirección de red ni la de difusión")
    return address


def _isard_networks(gateway: Gateway | None) -> list[ipaddress.IPv4Network]:
    networks = [ipaddress.IPv4Network(settings.gateway_isard_network, strict=False)]
    if gateway is not None and gateway.vpn_address:
        networks.append(ipaddress.IPv4Network(f"{gateway.vpn_address}/32"))
    return networks


def validate(net: Network, gateway: Gateway | None = None) -> None:
    """Comprueba la red; ``gateway`` (el de la maqueta, si lo tiene) añade sus restricciones."""
    try:
        subnet = ipaddress.IPv4Network(net.subnet.strip(), strict=True)
    except ValueError:
        raise ValidationError(f"«{net.subnet}» no es una subred IPv4 válida (p. ej. 192.168.0.0/24)") from None
    if not subnet.is_private or subnet.is_loopback or subnet.is_link_local:
        raise ValidationError("La subred local debe ser privada (10.0.0.0/8, 172.16.0.0/12 o 192.168.0.0/16)")
    prefix = settings.gateway_published_prefix
    if subnet.prefixlen != prefix:
        raise ValidationError(
            f"La subred local debe ser /{prefix}, del mismo tamaño que la que ve IsardVDI"
        )
    for isard in _isard_networks(gateway):
        if subnet.overlaps(isard):
            raise ValidationError(f"La subred local no puede solaparse con las redes de IsardVDI ({isard})")
    if gateway is not None and gateway.wan_address:
        try:
            wan = ipaddress.IPv4Interface(gateway.wan_address).network
        except ValueError:
            wan = None
        if wan is not None and subnet.overlaps(wan):
            raise ValidationError(
                f"La subred local se solapa con la red del centro en la que está el gateway ({wan})"
            )

    router = _address(net.router_ip, "La IP del gateway", subnet)
    devices: dict[ipaddress.IPv4Address, str] = {}
    if len(net.devices) > MAX_DEVICES:
        raise ValidationError(f"Como mucho {MAX_DEVICES} equipos")
    for device in net.devices:
        name = device.name.strip()
        if not name:
            raise ValidationError("Cada equipo necesita un nombre")
        address = _address(device.ip, f"La IP de «{name}»", subnet)
        if address == router:
            raise ValidationError(f"«{name}» tiene la misma IP que el gateway ({router})")
        if address in devices:
            raise ValidationError(f"«{name}» y «{devices[address]}» tienen la misma IP ({address})")
        devices[address] = name

    if net.dhcp_enabled:
        start = _address(net.dhcp_start, "El inicio del rango DHCP", subnet)
        end = _address(net.dhcp_end, "El final del rango DHCP", subnet)
        if start > end:
            raise ValidationError("El rango DHCP empieza después de terminar")
        if start <= router <= end:
            raise ValidationError(f"La IP del gateway ({router}) está dentro del rango DHCP")
        for address, name in devices.items():
            if start <= address <= end:
                raise ValidationError(f"La IP fija de «{name}» ({address}) está dentro del rango DHCP")


# ── Guardado ──────────────────────────────────────────────────────────────────


def normalize(net: Network) -> Network:
    return Network(
        subnet=str(ipaddress.IPv4Network(net.subnet.strip(), strict=True)),
        router_ip=str(ipaddress.IPv4Address(net.router_ip.strip())),
        dhcp_enabled=net.dhcp_enabled,
        dhcp_start=net.dhcp_start.strip(),
        dhcp_end=net.dhcp_end.strip(),
        devices=tuple(Device(d.name.strip(), str(ipaddress.IPv4Address(d.ip.strip()))) for d in net.devices),
    )


_APPLIED_FIELDS = ("subnet", "router_ip", "dhcp_enabled", "dhcp_start", "dhcp_end")


def changes_gateway_config(current: Network, new: Network) -> bool:
    """¿Cambia algo de lo que aplica el gateway? (Los equipos son solo información.)"""
    new = normalize(new)
    if not new.dhcp_enabled:
        new = Network(**{**new.__dict__, "dhcp_start": current.dhcp_start, "dhcp_end": current.dhcp_end})
    return any(getattr(current, f) != getattr(new, f) for f in _APPLIED_FIELDS)


def apply(db: Session, mockup: Mockup, net: Network, gateway: Gateway | None) -> bool:
    """Valida y guarda la red de la maqueta; sin ``commit``. ¿Ha cambiado lo que aplica el gateway?"""
    validate(net, gateway)
    net = normalize(net)
    current = of_mockup(mockup) if mockup.id and mockup.lan_subnet else None
    if not net.dhcp_enabled:
        # Sin DHCP, el rango no se aplica: se conserva el anterior para no perderlo.
        keep = current or DEFAULT
        net = Network(**{**net.__dict__, "dhcp_start": keep.dhcp_start, "dhcp_end": keep.dhcp_end})
    mockup.lan_subnet = net.subnet
    mockup.lan_router_ip = net.router_ip
    mockup.lan_dhcp_enabled = net.dhcp_enabled
    mockup.lan_dhcp_start = net.dhcp_start
    mockup.lan_dhcp_end = net.dhcp_end
    if current is None or current.devices != net.devices:
        mockup.devices.clear()
        db.flush()
        for position, device in enumerate(net.devices):
            mockup.devices.append(MockupDevice(name=device.name, ip=device.ip, position=position))
    if current is None:
        return True
    return any(getattr(current, f) != getattr(net, f) for f in _APPLIED_FIELDS)
