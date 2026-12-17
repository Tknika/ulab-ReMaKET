from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class TunnelCause(StrEnum):
    """Causa más probable de que un gateway en línea no tenga túnel con IsardVDI."""

    DNS = "DNS"  # el gateway no resuelve el nombre del endpoint
    ISARD_VPN = "ISARD_VPN"  # ningún gateway con ese endpoint tiene túnel: el servicio VPN de IsardVDI
    UNREACHABLE = "UNREACHABLE"  # el endpoint responde al ping de otros gateways, pero no al de este
    NETWORK_CHANGED = "NETWORK_CHANGED"  # el gateway está en otra red que cuando funcionaba
    PORT_BLOCKED = "PORT_BLOCKED"  # llega al endpoint (ping) y otros gateways conectan, pero este no
    NEVER_CONNECTED = "NEVER_CONNECTED"  # no ha conectado nunca con esta Remote VPN
    LOST = "LOST"  # funcionaba y ha dejado de hacerlo, sin más pistas


class GatewayTunnelDiagnosis(BaseModel):
    """Por qué un gateway no tiene túnel con IsardVDI: la causa probable y sus pruebas."""

    cause: TunnelCause
    # Endpoint de la Remote VPN (host:puerto) y lo que ha comprobado el gateway: si
    # resuelve el nombre, a qué IP y si esa IP le responde al ping (nulos si su
    # agente no lo comprueba).
    endpoint: str | None
    dns_ok: bool | None
    endpoint_ip: str | None
    ping_ok: bool | None
    # Última vez que funcionó con esta Remote VPN y la IP que tenía entonces en la
    # red del centro (nulas si nunca).
    last_up_at: datetime | None
    last_up_wan: str | None
    # Otros gateways en línea con el mismo endpoint: con túnel y sin él, y si a
    # alguno le responde el endpoint al ping.
    others_up: int
    others_down: int
    others_ping_ok: bool


class GatewayConfigState(StrEnum):
    """Configuración del gateway respecto a la que pide ReMaKET."""

    APPLIED = "APPLIED"  # el gateway tiene la versión deseada
    PENDING = "PENDING"  # aún no la ha aplicado
    FAILED = "FAILED"  # la intentó aplicar y volvió a la anterior
    UNAVAILABLE = "UNAVAILABLE"  # ReMaKET no puede generarla (falta la clave, datos no válidos)


class GatewayAction(StrEnum):
    """Acciones remotas: viajan en la respuesta del heartbeat (el gateway no expone nada)."""

    REBOOT = "reboot"
    RETRY_CONFIG = "retry-config"  # vuelve a intentar la versión que falló
    SEND_LOG = "send-log"  # envía las últimas líneas de su registro
    BACKUP = "backup"  # envía su /export (copia de la configuración)


#: Intervalos de heartbeat que la administración puede elegir para un gateway (segundos).
HeartbeatInterval = Literal[30, 60, 120, 300]


class GatewayStatusResponse(BaseModel):
    """Estado de un gateway, para el profesorado de su centro."""

    id: str
    name: str
    connection: GatewayConnection
    tunnel: GatewayTunnel
    last_seen_at: datetime | None
    tunnel_handshake_at: datetime | None
    # Equipos de la maqueta asignada que responden al ping del gateway.
    devices_up: int = 0
    devices_total: int = 0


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
    # Solo si el túnel está caído.
    tunnel_diagnosis: GatewayTunnelDiagnosis | None = None
    # Intervalo de heartbeat elegido (nulo: el global, que va aparte).
    heartbeat_interval: HeartbeatInterval | None
    heartbeat_interval_default: int
    # IsardVDI: subred publicada, Remote VPN subida y grupo al día.
    published_subnet: str | None
    vpn_configured: bool
    isard_synced: bool
    # Red local de la maqueta y configuración aplicada en el gateway.
    lan_interface: str
    local_subnet: str
    router_ip: str
    config_state: GatewayConfigState
    config_applied_at: datetime | None
    config_error: str | None
    # Contraseña de admin custodiada (nunca se envía aquí), si el gateway ya la
    # tiene aplicada y su última consulta.
    admin_password_custodied: bool
    admin_password_set_at: datetime | None
    admin_password_applied: bool
    admin_password_revealed_at: datetime | None
    admin_password_revealed_by: str | None
    # Acción remota a la espera del siguiente heartbeat, y la última entregada.
    pending_action: GatewayAction | None
    pending_action_at: datetime | None
    pending_action_by: str | None
    last_action: GatewayAction | None
    last_action_at: datetime | None
    log_received_at: datetime | None
    # Copias de la configuración: la última comprobación y el último cambio
    # manual que nadie ha revisado.
    backup_checked_at: datetime | None
    manual_change_at: datetime | None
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


class GatewayAdminPassword(BaseModel):
    """Credenciales de administración del gateway (la consulta queda registrada)."""

    username: str
    password: str
    set_at: datetime | None
    # ¿Ha informado ya el gateway de que tiene esta contraseña? Si no, puede
    # seguir con la anterior, que se conserva hasta entonces.
    applied: bool
    previous_password: str | None


class GatewayActionInput(BaseModel):
    action: GatewayAction

    model_config = {"extra": "forbid"}


class GatewayLogLine(BaseModel):
    time: str = Field(default="", max_length=32)
    topics: list[str] = Field(default_factory=list, max_length=8)
    message: str = Field(default="", max_length=1000)

    model_config = ConfigDict(extra="ignore")

    @field_validator("topics", mode="before")
    @classmethod
    def _split_topics(cls, value: object) -> object:
        # RouterOS 7 los da como lista; algunas versiones, separados por comas.
        return value.split(",") if isinstance(value, str) else value


class GatewayLog(BaseModel):
    """Últimas líneas del registro del gateway (las envía cuando se le pide)."""

    received_at: datetime | None
    lines: list[GatewayLogLine]


class GatewayBackupResponse(BaseModel):
    """Copia de la configuración de un gateway (el contenido se descarga aparte)."""

    id: str
    created_at: datetime
    routeros_version: str | None
    size: int
    manual_change: bool
    changed_sections: list[str] | None
    reviewed_at: datetime | None
    reviewed_by: str | None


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
    """Lo que decide la administración: nombre, centro (la maqueta, el centro) e intervalo."""

    # Va en nombres de IsardVDI (grupo y Remote VPN) y de ficheros (copias): sin espacios,
    # comillas, barras ni caracteres fuera de ASCII.
    name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    training_center_id: str | None = None
    # Opción avanzada: nulo, el intervalo global. Si no se envía, no cambia.
    heartbeat_interval: HeartbeatInterval | None = None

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
    # Diagnóstico (agente v2): endpoint configurado (nombre o IP), la IP a la que
    # lo resuelve (vacía si no lo resuelve) y si esa IP le responde al ping.
    endpoint: str = Field(default="", max_length=255)
    resolved: str | None = Field(default=None, max_length=64)
    ping: bool | None = None

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class DeviceCheck(BaseModel):
    """Resultado del ping del gateway a un equipo de la maqueta."""

    ip: str = Field(max_length=15)
    up: bool = False

    model_config = ConfigDict(extra="ignore")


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
    # Versión de la configuración aplicada y último fallo al aplicar otra.
    config: str = Field(default="", max_length=64)
    config_error: str = Field(default="", alias="config-error", max_length=500)
    devices: list[DeviceCheck] = Field(default_factory=list, max_length=64)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class GatewayHeartbeatResponse(BaseModel):
    # Segundos hasta el siguiente heartbeat; el gateway ajusta su scheduler.
    interval: int
    # Versión de la configuración que debe tener (nula si no se puede generar).
    config: str | None = None
    # IP locales de los equipos de la maqueta a los que hacer ping en el siguiente.
    devices: list[str] = []
    # Acción remota pedida por la administración (se entrega una sola vez).
    action: GatewayAction | None = None


class GatewayConfigApplied(BaseModel):
    """El gateway confirma que ha aplicado una versión de su configuración."""

    config: str = Field(min_length=1, max_length=64)

    model_config = ConfigDict(extra="ignore")


class GatewayLogReport(BaseModel):
    """Registro que envía el gateway cuando se le pide (``send-log``)."""

    lines: list[GatewayLogLine] = Field(default_factory=list, max_length=200)

    model_config = ConfigDict(extra="ignore")


class GatewayBackupReport(BaseModel):
    """``/export`` que envía el gateway cuando se le pide (``backup``)."""

    export: str = Field(max_length=1_000_000)

    model_config = ConfigDict(extra="ignore")
