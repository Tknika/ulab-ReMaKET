from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class GatewayConnection(StrEnum):
    """Conexión del gateway con ReMaKET, según sus heartbeats."""

    PENDING = "PENDING"  # aún no se ha dado de alta
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"


class GatewayTunnel(StrEnum):
    """Túnel WireGuard del gateway hacia IsardVDI."""

    NOT_CONFIGURED = "NOT_CONFIGURED"  # el gateway no tiene ningún peer WireGuard
    UP = "UP"  # handshake reciente
    DOWN = "DOWN"
    UNKNOWN = "UNKNOWN"  # el gateway no informa (pendiente o desconectado)


class GatewayStatusResponse(BaseModel):
    """Estado de un gateway, para el profesorado de su centro."""

    id: str
    name: str
    connection: GatewayConnection
    tunnel: GatewayTunnel
    last_seen_at: datetime | None
    tunnel_handshake_at: datetime | None


class CenterGatewayResponse(GatewayStatusResponse):
    """Gateway del centro, con la maqueta a la que lo ha asignado el profesorado."""

    mockup_id: str | None
    mockup_name: str | None


class GatewayResponse(CenterGatewayResponse):
    """Todos los datos de un gateway, para la administración."""

    training_center_id: str | None
    training_center_name: str | None
    enrolled_at: datetime | None
    # Caducidad del código de alta pendiente (nulo si no hay ninguno).
    enrollment_expires_at: datetime | None
    serial: str | None
    model: str | None
    routeros_version: str | None
    agent_version: int | None
    agent_outdated: bool
    wan_address: str | None
    uptime_seconds: int | None
    cpu_load: int | None
    free_memory: int | None
    tunnel_peers: int | None
    # IsardVDI: subred publicada, Remote VPN subida y grupo al día.
    published_subnet: str | None
    vpn_configured: bool
    isard_synced: bool
    created_at: datetime


class GatewayIsardSetup(BaseModel):
    """Lo que tiene que hacer un admin de IsardVDI para conectar el gateway, y su estado."""

    gateway_id: str
    gateway_name: str
    # Datos para crear la Remote VPN en IsardVDI.
    vpn_name: str
    published_subnet: str
    isard_group_name: str
    # ¿Ha creado ya el worker el grupo de IsardVDI del gateway?
    isard_group_ready: bool
    # ¿Está el usuario de la maqueta asignada en ese grupo?
    isard_synced: bool
    # .conf subido (sin secretos).
    vpn_configured: bool
    vpn_address: str | None
    vpn_endpoint: str | None
    vpn_configured_at: datetime | None


class GatewayVpnConfInput(BaseModel):
    """El .conf que descarga IsardVDI para la Remote VPN del gateway."""

    conf: str = Field(min_length=1, max_length=4096)

    model_config = {"extra": "forbid"}


class GatewayEnrollmentResponse(BaseModel):
    """Código de alta recién generado. Solo se muestra una vez."""

    gateway: GatewayResponse
    # Orden que se ejecuta en el terminal del gateway para darlo de alta.
    command: str
    expires_at: datetime


class GatewayInput(BaseModel):
    """Lo que decide la administración: nombre y centro (la maqueta, el centro)."""

    # Va en nombres de IsardVDI (grupo y Remote VPN) y de ficheros (copias): sin espacios,
    # comillas, barras ni caracteres fuera de ASCII.
    name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    training_center_id: str | None = None

    model_config = {"extra": "forbid"}


class GatewayAssignment(BaseModel):
    """Maqueta del centro a la que se asigna el gateway (nula: sin asignar)."""

    mockup_id: str | None = None

    model_config = {"extra": "forbid"}


# ── Lo que envía el gateway ────────────────────────────────────────────────────


class WireguardPeerReport(BaseModel):
    interface: str = Field(default="", max_length=64)
    # Segundos desde el último handshake; nulo si nunca lo ha habido.
    last_handshake: int | None = Field(default=None, alias="last-handshake", ge=0)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class GatewayHeartbeat(BaseModel):
    """Estado que envía el agente del gateway (claves con guiones, al estilo RouterOS)."""

    serial: str = Field(default="", max_length=64)
    model: str = Field(default="", max_length=128)
    version: str = Field(default="", max_length=64)
    uptime: int | None = Field(default=None, ge=0)
    cpu_load: int | None = Field(default=None, alias="cpu-load", ge=0, le=100)
    free_memory: int | None = Field(default=None, alias="free-memory", ge=0)
    wan_address: str = Field(default="", alias="wan-address", max_length=64)
    wireguard: list[WireguardPeerReport] = Field(default_factory=list, max_length=32)
    agent_version: int | None = Field(default=None, alias="agent-version", ge=0)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class GatewayHeartbeatResponse(BaseModel):
    # Segundos hasta el siguiente heartbeat; el gateway ajusta su scheduler.
    interval: int
