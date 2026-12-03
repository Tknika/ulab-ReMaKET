"""Configuración completa de un gateway (RouterOS), tal como la pide ReMaKET.

El script es **idempotente**: todo lo que añade lleva el comentario ``remaket``
y, al aplicarlo, primero se borra lo anterior y luego se vuelve a crear. Nunca
toca la dirección de ``ether1`` ni su cliente DHCP (la conexión del gateway con
ReMaKET; solo le pone cortafuegos de entrada, que deja pasar las respuestas),
y el agente vuelve a la última versión buena si tras aplicarlo no puede hablar
con ReMaKET.

Contenido:

- el agente actualizado (así el gateway se actualiza solo);
- la contraseña del usuario ``admin``, que custodia ReMaKET;
- la LAN de la maqueta: la IP del gateway (desactiva cualquier otra de esa
  interfaz, p. ej. la de fábrica si la subred es otra) y, si se pide, un
  servidor DHCP propio (desactiva los demás de esa interfaz, como el de
  fábrica, y usa su red DHCP si ya hay una para esa subred). Lo que no es de
  ReMaKET se desactiva en vez de borrarse: así el agente puede deshacer la
  primera configuración si falla (no hay una anterior a la que volver);
- con la Remote VPN subida: el túnel WireGuard hacia IsardVDI, las rutas a las
  redes de sus máquinas, el **NAT 1:1** (subred publicada → subred local) y el
  ``masquerade`` hacia la LAN (los equipos de la maqueta ven al gateway como
  origen, así que funciona aunque no tengan puerta de enlace), y el
  **cortafuegos**: desde IsardVDI solo se llega a la maqueta (ni a la red del
  centro ni a la gestión del gateway, salvo ICMP);
- el **endurecimiento** del gateway: desde la red del centro (``ether1``) solo
  entran las respuestas a lo que abre el propio gateway y el ping (como la
  configuración de fábrica de MikroTik), salvo desde las redes de gestión que
  se indiquen; y se apagan los servicios que no se usan (telnet, ftp, api,
  api-ssl, bandwidth-server, mac-telnet). WinBox, SSH y WebFig siguen
  disponibles desde la LAN de la maqueta, con la contraseña custodiada.
"""

import hashlib
import ipaddress
import re
from dataclasses import dataclass

#: Nombre de la interfaz WireGuard hacia IsardVDI.
TUNNEL = "remaket-isard"
#: Comentario de todo lo que añade ReMaKET.
TAG = "remaket"
#: Interfaz por la que el gateway sale a la red del centro (y a ReMaKET).
WAN = "ether1"
#: Servicios de RouterOS que no se usan y se apagan.
UNUSED_SERVICES = ("telnet", "ftp", "api", "api-ssl")

_IFACE = re.compile(r"^[A-Za-z0-9_.\-]{1,32}$")
_HOST = re.compile(r"^[A-Za-z0-9.\-]{1,253}$")
_WG_KEY = re.compile(r"^[A-Za-z0-9+/]{43}=$")
_PASSWORD = re.compile(r"^[A-Za-z0-9]{12,64}$")


@dataclass(frozen=True)
class Tunnel:
    """Remote VPN de IsardVDI (datos de su .conf)."""

    address: str  # IP /32 del gateway en la red de IsardVDI
    private_key: str
    peer_public_key: str
    endpoint_host: str
    endpoint_port: int
    allowed_ips: tuple[str, ...]  # redes de las máquinas de IsardVDI
    mtu: int | None = None
    keepalive: int | None = None


@dataclass(frozen=True)
class GatewayConfig:
    agent_source: str  # ya escapado (routeros.agent_source)
    lan_interface: str
    router_ip: str
    local_subnet: str
    published_subnet: str | None
    tunnel: Tunnel | None
    admin_password: str | None = None
    # Rango DHCP (inicio, fin) en la LAN, o None sin DHCP.
    dhcp_range: tuple[str, str] | None = None
    # Redes desde las que se puede administrar el gateway por la red del centro.
    management_networks: tuple[str, ...] = ()


def _validate(c: GatewayConfig) -> None:
    if not _IFACE.match(c.lan_interface):
        raise ValueError("Interfaz LAN no válida")
    local = ipaddress.IPv4Network(c.local_subnet, strict=True)
    if ipaddress.IPv4Address(c.router_ip) not in local:
        raise ValueError("La IP del gateway no está en la subred local")
    if c.admin_password is not None and not _PASSWORD.match(c.admin_password):
        raise ValueError("Contraseña de admin no válida")
    for net in c.management_networks:
        ipaddress.IPv4Network(net, strict=False)
    if c.dhcp_range is not None:
        start, end = (ipaddress.IPv4Address(a) for a in c.dhcp_range)
        if not (start in local and end in local and start <= end):
            raise ValueError("Rango DHCP no válido")
    if c.tunnel is None:
        return
    t = c.tunnel
    if c.published_subnet is None:
        raise ValueError("Falta la subred publicada")
    published = ipaddress.IPv4Network(c.published_subnet, strict=True)
    if published.prefixlen != local.prefixlen:
        raise ValueError("La subred publicada y la local deben tener el mismo tamaño (NAT 1:1)")
    ipaddress.IPv4Address(t.address)
    for net in t.allowed_ips:
        ipaddress.IPv4Network(net, strict=False)
    if not (_WG_KEY.match(t.private_key) and _WG_KEY.match(t.peer_public_key)):
        raise ValueError("Claves WireGuard no válidas")
    if not _HOST.match(t.endpoint_host) or not 0 < t.endpoint_port < 65536:
        raise ValueError("Endpoint no válido")


def _at_top(menu: str, rules: list[str]) -> list[str]:
    """Añade reglas al principio de ``menu``, en el orden dado (por delante de las de fábrica)."""
    lines = []
    for rule in reversed(rules):
        lines.append(
            f":if ([:len [{menu} find]] = 0) do={{ {menu} add {rule} }} "
            f"else={{ {menu} add {rule} place-before=[:pick [{menu} find] 0] }}"
        )
    return lines


def render_config(c: GatewayConfig) -> str:
    _validate(c)
    lan = c.lan_interface
    prefix = ipaddress.IPv4Network(c.local_subnet).prefixlen
    tag = f'comment="{TAG}"'
    out = [
        "# ReMaKET: configuración del gateway. La genera ReMaKET; no se edita a mano.",
        f'# Todo lo que añade lleva el comentario "{TAG}" y se sustituye entero en cada aplicación.',
        # Comprobaciones antes de tocar nada: si fallan, el import se detiene sin cambios.
        f':if ([:len [/interface find where name="{lan}"]] = 0) do={{ :error "ReMaKET: no existe la interfaz LAN {lan}" }}',
        # Limpieza de lo que añadió ReMaKET la vez anterior.
        f'/ip firewall filter remove [find where comment="{TAG}"]',
        f'/ip firewall nat remove [find where comment="{TAG}"]',
        f'/ip route remove [find where comment="{TAG}"]',
        f'/ip address remove [find where comment="{TAG}"]',
        f'/interface wireguard peers remove [find where comment="{TAG}"]',
        f'/interface wireguard remove [find where name="{TUNNEL}"]',
        '/ip dhcp-server remove [find where name="remaket-dhcp"]',
        f'/ip dhcp-server network remove [find where comment="{TAG}"]',
        '/ip pool remove [find where name="remaket-lan"]',
        # Agente: así el gateway se actualiza solo.
        # (con la política reboot, para reiniciarse cuando lo pide la administración).
        f'/system script set [find where name="remaket-heartbeat"] '
        f'policy=read,write,test,policy,sensitive,reboot source="{c.agent_source}"',
        *(
            [
                # Contraseña custodiada por ReMaKET (si alguien renombró admin, no se toca).
                f':if ([:len [/user find where name="admin"]] > 0) '
                f'do={{ /user set [find where name="admin"] password="{c.admin_password}" }}'
            ]
            if c.admin_password
            else []
        ),
        # LAN: solo la IP del gateway. Las demás (p. ej. la de fábrica si la subred cambia) se
        # desactivan; si ya tiene justo esa, se respeta (y se activa).
        f'/ip address set [find where interface="{lan}" and address!="{c.router_ip}/{prefix}" and !dynamic] '
        "disabled=yes",
        f':if ([:len [/ip address find where interface="{lan}" and address="{c.router_ip}/{prefix}"]] = 0) '
        f'do={{ /ip address add address={c.router_ip}/{prefix} interface="{lan}" {tag} }} '
        f'else={{ /ip address set [find where interface="{lan}" and address="{c.router_ip}/{prefix}"] disabled=no }}',
        # DHCP: solo el de ReMaKET (los demás de la LAN, como el de fábrica, se desactivan).
        f'/ip dhcp-server set [find where interface="{lan}" and name!="remaket-dhcp"] disabled=yes',
    ]
    if c.dhcp_range is not None:
        start, end = c.dhcp_range
        out += [
            f'/ip pool add name=remaket-lan ranges={start}-{end} {tag}',
            # Red DHCP: RouterOS no admite dos para la misma subred, y la de fábrica ya es la de
            # 192.168.88.0/24. Si ya hay una, se usa con la IP del gateway como puerta de enlace.
            f':if ([:len [/ip dhcp-server network find where address="{c.local_subnet}"]] = 0) '
            f"do={{ /ip dhcp-server network add address={c.local_subnet} gateway={c.router_ip} {tag} }} "
            f'else={{ /ip dhcp-server network set [find where address="{c.local_subnet}"] gateway={c.router_ip} }}',
            f'/ip dhcp-server add name=remaket-dhcp interface="{lan}" address-pool=remaket-lan '
            f"lease-time=1h {tag}",
        ]
    out += [
        # Servicios que no se usan (WinBox, SSH y WebFig se quedan para la gestión in situ).
        f"/ip service set {','.join(UNUSED_SERVICES)} disabled=yes",
        "/tool bandwidth-server set enabled=no",
        "/tool mac-server set allowed-interface-list=none",
        "/ip ssh set strong-crypto=yes",
        # En hora: sin ella no se puede validar el certificado de ReMaKET.
        ":if ([:len [/system ntp client get servers]] = 0) do={ /system ntp client set servers=pool.ntp.org }",
        "/system ntp client set enabled=yes",
    ]
    out += _at_top(
        "/ip firewall filter",
        [
            # Red del centro → gateway: solo respuestas, ping y las redes de gestión.
            f'chain=input in-interface="{WAN}" connection-state=established,related,untracked '
            f"action=accept {tag}",
            f'chain=input in-interface="{WAN}" protocol=icmp action=accept {tag}',
            *[
                f'chain=input in-interface="{WAN}" src-address={net} action=accept {tag}'
                for net in c.management_networks
            ],
            f'chain=input in-interface="{WAN}" action=drop {tag}',
        ],
    )
    t = c.tunnel
    if t is not None:
        mtu = f" mtu={t.mtu}" if t.mtu else ""
        keepalive = f" persistent-keepalive={t.keepalive}s" if t.keepalive else ""
        allowed = ",".join(t.allowed_ips)
        out += [
            f'/interface wireguard add name="{TUNNEL}" private-key="{t.private_key}"{mtu} {tag}',
            f'/interface wireguard peers add interface="{TUNNEL}" public-key="{t.peer_public_key}" '
            f'endpoint-address="{t.endpoint_host}" endpoint-port={t.endpoint_port} '
            f"allowed-address={allowed}{keepalive} {tag}",
            f'/ip address add address={t.address}/32 interface="{TUNNEL}" {tag}',
        ]
        out += [f'/ip route add dst-address={net} gateway="{TUNNEL}" {tag}' for net in t.allowed_ips]
        out += _at_top(
            "/ip firewall nat",
            [
                f'chain=dstnat in-interface="{TUNNEL}" dst-address={c.published_subnet} '
                f"action=netmap to-addresses={c.local_subnet} {tag}",
                *[
                    f'chain=srcnat src-address={net} out-interface="{lan}" action=masquerade {tag}'
                    for net in t.allowed_ips
                ],
            ],
        )
        out += _at_top(
            "/ip firewall filter",
            [
                # Gestión del gateway: desde IsardVDI solo ICMP.
                f'chain=input in-interface="{TUNNEL}" protocol=icmp action=accept {tag}',
                f'chain=input in-interface="{TUNNEL}" action=drop {tag}',
                # Máquinas de IsardVDI → maqueta (solo lo traducido por el NAT 1:1).
                f'chain=forward in-interface="{TUNNEL}" out-interface="{lan}" '
                f"connection-nat-state=dstnat action=accept {tag}",
                f'chain=forward in-interface="{lan}" out-interface="{TUNNEL}" '
                f"connection-state=established,related action=accept {tag}",
                # Nada más: ni la red del centro ni conexiones hacia IsardVDI.
                f'chain=forward in-interface="{TUNNEL}" action=drop {tag}',
                f'chain=forward out-interface="{TUNNEL}" action=drop {tag}',
            ],
        )
    return "\n".join(out) + "\n"


def version(script: str) -> str:
    """Versión de una configuración: un resumen de su contenido."""
    return hashlib.sha256(script.encode()).hexdigest()[:16]
