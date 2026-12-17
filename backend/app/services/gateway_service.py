"""Gateways de las maquetas: alta, asignación, heartbeats y estado.

El gateway nunca expone servicios ni ReMaKET entra en él: es el gateway quien
llama a la API.

1. La administración crea el gateway en ReMaKET y obtiene una orden con un
   **código de un solo uso** (caduca en ``GATEWAY_ENROLLMENT_HOURS``).
2. Durante el aprovisionamiento, esa orden se ejecuta en el terminal del gateway: descarga
   el script de alta (``GET /gateways/enroll/{código}``), que instala el agente
   con un **secreto propio** del gateway. El código deja de valer al usarse.
3. El agente envía su estado cada ``GATEWAY_HEARTBEAT_SECONDS``
   (``POST /gateways/heartbeat``), autenticado con ese secreto.

**Asignación.** La administración asigna cada gateway a un centro; el
profesorado del centro decide a cuál de sus maquetas (desde la lista de
gateways del centro o desde la ficha de la maqueta). Así el gateway puede
prepararse antes de que exista la maqueta. Una maqueta tiene como mucho un
gateway, y no se le quita ni se le cambia mientras tiene una reserva en curso.

De código y secreto solo se guarda el SHA-256: son aleatorios y largos, así
que no hace falta un hash lento. Generar un código nuevo para un gateway ya
dado de alta permite repetir el alta (p. ej. tras resetearlo); el secreto
anterior sigue valiendo hasta que se usa el nuevo código.
"""

import hashlib
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, object_session, selectinload

from app import events
from app.config import settings
from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.integrations import routeros
from app.integrations.isard import get_isard_settings
from app.models import (
    AvailabilitySlot,
    Gateway,
    GatewayBackup,
    Mockup,
    MockupDevice,
    Reservation,
    TrainingCenter,
    User,
)
from app.models.enums import ReservationStatus
from app.queries import full_name
from app.schemas.gateway import (
    CenterGatewayResponse,
    GatewayAction,
    GatewayAdminPassword,
    GatewayBackupReport,
    GatewayBackupResponse,
    GatewayConnection,
    GatewayEnrollmentResponse,
    GatewayHeartbeat,
    GatewayHeartbeatResponse,
    GatewayInput,
    GatewayIsardSetup,
    GatewayLog,
    GatewayLogLine,
    GatewayLogReport,
    GatewayResponse,
    GatewayStatusResponse,
    GatewayTunnel,
    GatewayTunnelDiagnosis,
)
from app.services import (
    gateway_actions,
    gateway_admin,
    gateway_backups,
    gateway_config,
    gateway_tunnel,
    gateway_vpn,
    mockup_network,
)
from app.services.vm_schedule import Margins

#: Heartbeats que pueden faltar antes de dar el gateway por desconectado.
_MISSED_HEARTBEATS = 3
#: WireGuard renueva el handshake cada 2 minutos mientras el túnel está vivo.
_TUNNEL_HANDSHAKE_MAX = timedelta(minutes=3)


def _now() -> datetime:
    return datetime.now(UTC)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def api_url() -> str:
    """URL de la API tal como la ven los gateways."""
    return (settings.gateway_api_url or f"{settings.web_url.rstrip('/')}/api").rstrip("/")


def heartbeat_interval(gateway: Gateway | None = None) -> int:
    """Intervalo de heartbeat del gateway: el suyo o, si no tiene, el global."""
    if gateway is not None and gateway.heartbeat_interval is not None:
        return gateway.heartbeat_interval
    return max(10, settings.gateway_heartbeat_seconds)


def _send_interval(gateway: Gateway) -> int:
    """Intervalo que se envía ahora al gateway, y lo que puede tardar su siguiente heartbeat."""
    interval = heartbeat_interval(gateway)
    previous = gateway.heartbeat_interval_sent or interval
    gateway.heartbeat_interval_sent = interval
    gateway.heartbeat_expected_gap = max(previous, interval)
    return interval


def _stale_after(gateway: Gateway) -> timedelta:
    """Sin noticias del gateway durante este tiempo, se da por desconectado."""
    gap = gateway.heartbeat_expected_gap or heartbeat_interval(gateway)
    return timedelta(seconds=gap * _MISSED_HEARTBEATS)


# ── Estado ────────────────────────────────────────────────────────────────────


def connection(gateway: Gateway, now: datetime | None = None) -> GatewayConnection:
    if gateway.secret_hash is None:
        return GatewayConnection.PENDING
    last_seen = gateway.last_seen_at
    if last_seen is None or (now or _now()) - last_seen > _stale_after(gateway):
        return GatewayConnection.OFFLINE
    return GatewayConnection.ONLINE


def tunnel(gateway: Gateway, now: datetime | None = None) -> GatewayTunnel:
    if connection(gateway, now) is not GatewayConnection.ONLINE:
        return GatewayTunnel.UNKNOWN
    if not gateway.tunnel_peers:
        return GatewayTunnel.NOT_CONFIGURED
    handshake = gateway.tunnel_handshake_at
    last_seen = gateway.last_seen_at
    # Se compara con el último heartbeat, que es cuando el gateway lo midió.
    if handshake is None or last_seen is None or last_seen - handshake > _TUNNEL_HANDSHAKE_MAX:
        return GatewayTunnel.DOWN
    return GatewayTunnel.UP


def device_reachable(device: MockupDevice, gateway: Gateway | None, now: datetime | None = None) -> bool | None:
    """¿Responde el equipo? Nulo si el gateway no informa o el dato es antiguo."""
    now = now or _now()
    if gateway is None or connection(gateway, now) is not GatewayConnection.ONLINE:
        return None
    checked = device.checked_at
    if checked is None or device.reachable is None or now - checked > _stale_after(gateway):
        return None
    return device.reachable


def to_status(gateway: Gateway, now: datetime | None = None) -> GatewayStatusResponse:
    now = now or _now()
    devices = gateway.mockup.devices if gateway.mockup is not None else []
    return GatewayStatusResponse(
        devices_up=sum(1 for d in devices if device_reachable(d, gateway, now) is True),
        devices_total=len(devices),
        id=gateway.id,
        name=gateway.name,
        connection=connection(gateway, now),
        tunnel=tunnel(gateway, now),
        last_seen_at=gateway.last_seen_at,
        tunnel_handshake_at=gateway.tunnel_handshake_at,
    )


def _badge(gateway: Gateway, now: datetime) -> tuple:
    """Lo que se ve de un gateway en las listas, sin la hora de la última señal."""
    status = to_status(gateway, now)
    devices = gateway.mockup.devices if gateway.mockup is not None else []
    reachable = tuple((d.id, device_reachable(d, gateway, now)) for d in devices)
    return (status.connection, status.tunnel, status.devices_up, status.devices_total), reachable


def to_center_response(gateway: Gateway, now: datetime | None = None) -> CenterGatewayResponse:
    return CenterGatewayResponse(
        **to_status(gateway, now).model_dump(),
        mockup_id=gateway.mockup_id,
        mockup_name=gateway.mockup.name if gateway.mockup else None,
    )


def _tunnel_diagnosis(
    gateway: Gateway, now: datetime, candidates: list[Gateway] | None
) -> GatewayTunnelDiagnosis | None:
    """Diagnóstico del túnel caído, comparando con los demás gateways del mismo endpoint."""
    if tunnel(gateway, now) is not GatewayTunnel.DOWN:
        return None
    if candidates is None:
        session = object_session(gateway)
        candidates = (
            session.query(Gateway).filter(Gateway.vpn_endpoint == gateway.vpn_endpoint).all()
            if session is not None and gateway.vpn_endpoint
            else []
        )
    others = [
        gateway_tunnel.Peer(up=state is GatewayTunnel.UP, ping_ok=g.tunnel_ping_ok)
        for g in gateway_tunnel.same_endpoint(gateway, candidates)
        if (state := tunnel(g, now)) in (GatewayTunnel.UP, GatewayTunnel.DOWN)
    ]
    return gateway_tunnel.diagnose(gateway, others)


def to_response(
    gateway: Gateway, now: datetime | None = None, candidates: list[Gateway] | None = None
) -> GatewayResponse:
    """Todos los datos del gateway; ``candidates``, los gateways con los que comparar su túnel."""
    now = now or _now()
    manual = gateway_backups.unreviewed_manual_change(gateway)
    expires = gateway.enrollment_expires_at
    pending_code = gateway.enrollment_token_hash and expires and expires > now
    return GatewayResponse(
        **to_center_response(gateway, now).model_dump(),
        training_center_id=gateway.training_center_id,
        training_center_name=gateway.training_center.name if gateway.training_center else None,
        enrolled_at=gateway.enrolled_at,
        enrollment_expires_at=expires if pending_code else None,
        serial=gateway.serial,
        model=gateway.model,
        routeros_version=gateway.routeros_version,
        agent_version=gateway.agent_version,
        agent_outdated=(
            gateway.agent_version is not None and gateway.agent_version < routeros.AGENT_VERSION
        ),
        wan_address=gateway.wan_address,
        uptime_seconds=gateway.uptime_seconds,
        cpu_load=gateway.cpu_load,
        free_memory=gateway.free_memory,
        tunnel_peers=gateway.tunnel_peers,
        tunnel_diagnosis=_tunnel_diagnosis(gateway, now, candidates),
        heartbeat_interval=gateway.heartbeat_interval,
        heartbeat_interval_default=heartbeat_interval(),
        published_subnet=gateway.published_subnet,
        vpn_configured=gateway.vpn_conf_encrypted is not None,
        isard_synced=gateway_vpn.isard_synced(gateway),
        lan_interface=gateway.lan_interface,
        local_subnet=mockup_network.for_gateway(gateway).subnet,
        router_ip=mockup_network.for_gateway(gateway).router_ip,
        config_state=gateway_config.state(gateway, api_url()),
        config_applied_at=gateway.config_applied_at,
        config_error=gateway.config_error,
        admin_password_custodied=gateway.admin_password_encrypted is not None,
        admin_password_set_at=gateway.admin_password_set_at,
        admin_password_applied=gateway.admin_password_confirmed_at is not None,
        admin_password_revealed_at=gateway.admin_password_revealed_at,
        admin_password_revealed_by=(
            full_name(gateway.admin_password_revealed_by) if gateway.admin_password_revealed_by else None
        ),
        pending_action=gateway.pending_action,
        pending_action_at=gateway.pending_action_at,
        pending_action_by=full_name(gateway.pending_action_by) if gateway.pending_action_by else None,
        last_action=gateway.last_action,
        last_action_at=gateway.last_action_at,
        log_received_at=gateway.log_received_at,
        backup_checked_at=gateway.backup_checked_at,
        manual_change_at=manual.created_at if manual else None,
        created_at=gateway.created_at or now,
    )


def status_for_mockup(mockup: Mockup) -> GatewayStatusResponse | None:
    return to_status(mockup.gateway) if mockup.gateway is not None else None


# ── Administración ────────────────────────────────────────────────────────────


def _get(db: Session, gateway_id: str) -> Gateway:
    gateway = db.get(Gateway, gateway_id)
    if gateway is None:
        raise NotFoundError("Gateway no encontrado")
    return gateway


def _get_locked(db: Session, gateway_id: str) -> Gateway:
    """El gateway, con su fila bloqueada y recién leída, para cambiar algo que también cambia el heartbeat."""
    gateway = db.get(Gateway, gateway_id, with_for_update=True, populate_existing=True)
    if gateway is None:
        raise NotFoundError("Gateway no encontrado")
    return gateway


def _lock(db: Session, gateway: Gateway) -> None:
    """Serializa las peticiones sobre un gateway (hasta el ``commit``) y relee sus datos."""
    db.refresh(gateway, with_for_update=True)


def _apply_input(db: Session, gateway: Gateway, dto: GatewayInput) -> None:
    name = dto.name.strip()
    clash = db.query(Gateway).filter(Gateway.name == name, Gateway.id != gateway.id).first()
    if clash is not None:
        raise ConflictError("Ya existe un gateway con ese nombre")
    if dto.training_center_id is not None and db.get(TrainingCenter, dto.training_center_id) is None:
        raise NotFoundError("Centro no encontrado")
    if dto.training_center_id != gateway.training_center_id:
        # Al cambiar de centro, el gateway deja la maqueta del centro anterior.
        if gateway.mockup_id is not None:
            ensure_not_in_use(db, gateway.mockup_id)
        gateway.mockup_id = None
    gateway.name = name
    gateway.training_center_id = dto.training_center_id
    # Llega al gateway en la respuesta de su siguiente heartbeat.
    if "heartbeat_interval" in dto.model_fields_set:
        gateway.heartbeat_interval = dto.heartbeat_interval


def _new_enrollment(gateway: Gateway) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = _now() + timedelta(hours=settings.gateway_enrollment_hours)
    gateway.enrollment_token_hash = _hash(token)
    gateway.enrollment_expires_at = expires
    return token, expires


def enrollment_command(token: str) -> str:
    """Orden de RouterOS que da de alta el gateway con un código."""
    url = f"{api_url()}/gateways/enroll/{token}"
    options = routeros.fetch_options(api_url())
    return f'/tool fetch{options} url="{url}" dst-path=remaket.rsc; /import remaket.rsc; /file remove remaket.rsc'


def _enrollment_response(
    db: Session, gateway: Gateway, token: str, expires: datetime
) -> GatewayEnrollmentResponse:
    gateway_vpn.commit_with_subnet(db, gateway)
    db.refresh(gateway)
    return GatewayEnrollmentResponse(
        gateway=to_response(gateway), command=enrollment_command(token), expires_at=expires
    )


def list_gateways(db: Session) -> list[GatewayResponse]:
    gateways = (
        db.query(Gateway)
        .options(
            joinedload(Gateway.mockup).selectinload(Mockup.devices),
            joinedload(Gateway.training_center),
            selectinload(Gateway.backups),
        )
        .order_by(Gateway.name)
        .all()
    )
    now = _now()
    return [to_response(g, now, gateways) for g in gateways]


def create_gateway(db: Session, dto: GatewayInput) -> GatewayEnrollmentResponse:
    gateway = Gateway()
    _apply_input(db, gateway, dto)
    token, expires = _new_enrollment(gateway)
    gateway_vpn.ensure_published_subnet(db, gateway)
    db.add(gateway)
    return _enrollment_response(db, gateway, token, expires)


def update_gateway(db: Session, gateway_id: str, dto: GatewayInput) -> GatewayResponse:
    gateway = _get(db, gateway_id)
    _apply_input(db, gateway, dto)
    db.commit()
    db.refresh(gateway)
    return to_response(gateway)


def renew_enrollment(db: Session, gateway_id: str) -> GatewayEnrollmentResponse:
    gateway = _get(db, gateway_id)
    token, expires = _new_enrollment(gateway)
    return _enrollment_response(db, gateway, token, expires)


def delete_gateway(db: Session, gateway_id: str) -> None:
    """Borra el gateway: su secreto deja de valer y el gateway ya no puede informar."""
    gateway = _get(db, gateway_id)
    if gateway.mockup_id is not None:
        ensure_not_in_use(db, gateway.mockup_id)
    db.delete(gateway)
    db.commit()


# ── Administración: conexión con IsardVDI ─────────────────────────────────────


def _isard_setup(gateway: Gateway) -> GatewayIsardSetup:
    return GatewayIsardSetup(
        gateway_id=gateway.id,
        gateway_name=gateway.name,
        vpn_name=gateway_vpn.isard_vpn_name(gateway),
        published_subnet=gateway.published_subnet or "",
        isard_group_name=gateway_vpn.isard_group_name(gateway),
        isard_group_ready=gateway.isard_group_id is not None,
        isard_synced=gateway_vpn.isard_synced(gateway),
        vpn_configured=gateway.vpn_conf_encrypted is not None,
        vpn_address=gateway.vpn_address,
        vpn_endpoint=gateway.vpn_endpoint,
        vpn_configured_at=gateway.vpn_configured_at,
    )


def isard_setup(db: Session, gateway_id: str) -> GatewayIsardSetup:
    gateway = _get(db, gateway_id)
    if not gateway.published_subnet:
        # Gateways creados antes de que existiera la subred publicada.
        gateway_vpn.ensure_published_subnet(db, gateway)
        gateway_vpn.commit_with_subnet(db, gateway)
        db.refresh(gateway)
    return _isard_setup(gateway)


def upload_vpn_conf(db: Session, gateway_id: str, text: str) -> GatewayIsardSetup:
    gateway = _get(db, gateway_id)
    gateway_vpn.store_conf(db, gateway, text)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Ese .conf ya es la Remote VPN de otro gateway") from None
    db.refresh(gateway)
    return _isard_setup(gateway)


def remove_vpn_conf(db: Session, gateway_id: str) -> GatewayIsardSetup:
    gateway = _get(db, gateway_id)
    gateway_vpn.clear_conf(gateway)
    db.commit()
    db.refresh(gateway)
    return _isard_setup(gateway)


# ── Administración: contraseña de admin del gateway ───────────────────────────


def reveal_admin_password(db: Session, gateway_id: str, admin: User) -> GatewayAdminPassword:
    gateway = _get(db, gateway_id)
    value = gateway_admin.reveal(db, gateway, admin)
    if value is None:
        raise NotFoundError(
            "Este gateway aún no tiene contraseña custodiada (se genera al darlo de alta)"
        )
    return GatewayAdminPassword(
        username="admin",
        password=value,
        set_at=gateway.admin_password_set_at,
        applied=gateway.admin_password_confirmed_at is not None,
        previous_password=gateway_admin.previous_password(gateway),
    )


def rotate_admin_password(db: Session, gateway_id: str, admin: User) -> GatewayResponse:
    gateway = _get_locked(db, gateway_id)
    gateway_admin.rotate(db, gateway, admin)
    db.refresh(gateway)
    return to_response(gateway)


def request_action(db: Session, gateway_id: str, action: GatewayAction, admin: User) -> GatewayResponse:
    gateway = _get_locked(db, gateway_id)
    failed = gateway_config.state(gateway, api_url()) is gateway_config.ConfigState.FAILED
    gateway_actions.request(gateway, action, admin, config_failed=failed)
    db.commit()
    db.refresh(gateway)
    return to_response(gateway)


def cancel_action(db: Session, gateway_id: str) -> GatewayResponse:
    gateway = _get_locked(db, gateway_id)
    gateway_actions.cancel(gateway)
    db.commit()
    db.refresh(gateway)
    return to_response(gateway)


def get_log(db: Session, gateway_id: str) -> GatewayLog:
    gateway = _get(db, gateway_id)
    return GatewayLog(
        received_at=gateway.log_received_at,
        lines=[GatewayLogLine.model_validate(line) for line in gateway.log_lines or []],
    )


# ── Profesorado: asignación a las maquetas del centro ─────────────────────────


def gateway_of_mockup(db: Session, mockup: Mockup) -> Gateway | None:
    return db.query(Gateway).filter(Gateway.mockup_id == mockup.id).first()


def ongoing_reservations(mockup_ids: Iterable[str]) -> Select[tuple[Reservation]]:
    """Reservas en curso de las maquetas.

    En curso = desde que se crea la máquina de la reserva hasta que se elimina
    (márgenes ``ISARD_LEAD_MINUTES`` y ``ISARD_GRACE_MINUTES``).
    """
    isard = get_isard_settings()
    margins = Margins.from_minutes(isard.lead_minutes, isard.grace_minutes)
    now = _now()
    return (
        select(Reservation)
        .join(AvailabilitySlot, Reservation.slot_id == AvailabilitySlot.id)
        .where(
            Reservation.mockup_id.in_(list(mockup_ids)),
            Reservation.status != ReservationStatus.CANCELLED,
            AvailabilitySlot.is_cancelled.is_(False),
            AvailabilitySlot.starts_at <= now + margins.lead,
            AvailabilitySlot.ends_at >= now - margins.grace,
        )
    )


def ensure_not_in_use(db: Session, mockup_id: str) -> None:
    """Impide cambiar la conexión de una maqueta mientras tiene una reserva en curso."""
    busy = db.scalars(ongoing_reservations([mockup_id]).limit(1)).first()
    if busy is not None:
        raise ConflictError(
            "La maqueta tiene una reserva en curso: haz este cambio cuando termine"
        )


def _center_gateway(db: Session, gateway_id: str, teacher: User) -> Gateway:
    gateway = db.get(Gateway, gateway_id)
    # Un gateway de otro centro se trata como inexistente.
    if gateway is None or gateway.training_center_id != teacher.training_center_id:
        raise NotFoundError("Gateway no encontrado")
    return gateway


def list_for_center(db: Session, teacher: User) -> list[CenterGatewayResponse]:
    if teacher.training_center_id is None:
        return []
    gateways = (
        db.query(Gateway)
        .options(joinedload(Gateway.mockup).selectinload(Mockup.devices))
        .filter(Gateway.training_center_id == teacher.training_center_id)
        .order_by(Gateway.name)
        .all()
    )
    now = _now()
    return [to_center_response(g, now) for g in gateways]


def _assign(db: Session, gateway: Gateway, mockup: Mockup | None) -> None:
    """Asigna (o libera, con ``None``) el gateway; sin ``commit``."""
    if mockup is not None and gateway.mockup_id == mockup.id:
        return
    if mockup is not None:
        if mockup.training_center_id != gateway.training_center_id:
            raise ForbiddenError("El gateway y la maqueta son de centros distintos")
        current = db.query(Gateway).filter(Gateway.mockup_id == mockup.id).first()
        if current is not None:
            raise ConflictError(f"La maqueta ya tiene el gateway «{current.name}»")
        # La máquina ya creada no recibiría el permiso de la VPN hasta reiniciarse.
        ensure_not_in_use(db, mockup.id)
    if gateway.mockup_id is not None:
        ensure_not_in_use(db, gateway.mockup_id)
    gateway.mockup_id = mockup.id if mockup else None


def _commit_assignment(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        # Dos asignaciones simultáneas a la misma maqueta: gana la primera.
        db.rollback()
        raise ConflictError("La maqueta ya tiene un gateway") from None


def assign_from_center(
    db: Session, gateway_id: str, mockup_id: str | None, teacher: User
) -> CenterGatewayResponse:
    """El profesorado asigna un gateway de su centro a una de sus maquetas (o lo libera)."""
    gateway = _center_gateway(db, gateway_id, teacher)
    mockup = None
    if mockup_id is not None:
        mockup = db.get(Mockup, mockup_id)
        if mockup is None or mockup.training_center_id != teacher.training_center_id:
            raise NotFoundError("Maqueta no encontrada")
    _assign(db, gateway, mockup)
    _commit_assignment(db)
    db.refresh(gateway)
    return to_center_response(gateway)


def set_mockup_gateway(db: Session, mockup: Mockup, gateway_id: str | None) -> None:
    """Fija el gateway de una maqueta desde su ficha; sin ``commit``.

    ``gateway_id`` nulo deja la maqueta sin gateway. El gateway debe ser del
    centro de la maqueta y estar libre.
    """
    current = db.query(Gateway).filter(Gateway.mockup_id == mockup.id).first() if mockup.id else None
    if current is not None and current.id == gateway_id:
        return
    if gateway_id is not None and mockup.id:
        # La máquina ya creada no recibiría el permiso de la VPN hasta reiniciarse.
        ensure_not_in_use(db, mockup.id)
    if current is not None:
        _assign(db, current, None)
        db.flush()
    if gateway_id is not None:
        gateway = db.get(Gateway, gateway_id)
        if gateway is None or gateway.training_center_id != mockup.training_center_id:
            raise NotFoundError("Gateway no encontrado")
        if gateway.mockup_id is not None:
            raise ConflictError(f"El gateway «{gateway.name}» ya está asignado a otra maqueta")
        gateway.mockup_id = mockup.id


# ── Lo que llama el gateway ────────────────────────────────────────────────────


def enroll(db: Session, token: str) -> str:
    """Canjea un código de alta por el script que instala el agente en el gateway."""
    gateway = db.query(Gateway).filter(Gateway.enrollment_token_hash == _hash(token)).first()
    expires = gateway.enrollment_expires_at if gateway else None
    if gateway is None or expires is None or expires <= _now():
        raise NotFoundError("Código de alta no válido o caducado")
    secret = secrets.token_urlsafe(32)
    gateway.secret_hash = _hash(secret)
    gateway.enrolled_at = _now()
    gateway.enrollment_token_hash = None
    gateway.enrollment_expires_at = None
    # Puede venir reseteado: la contraseña se confirma de nuevo al aplicarla.
    gateway.admin_password_confirmed_at = None
    gateway_admin.ensure_password(gateway)
    script = routeros.render_enrollment(
        api_url=api_url(), secret=secret, interval_seconds=heartbeat_interval(gateway)
    )
    # El scheduler se crea de nuevo: no hay intervalo anterior que esperar.
    gateway.heartbeat_interval_sent = None
    _send_interval(gateway)
    db.commit()
    return script


def authenticate(db: Session, secret: str) -> Gateway | None:
    """Gateway al que pertenece el secreto, o ``None`` si no es de ninguno."""
    return db.query(Gateway).filter(Gateway.secret_hash == _hash(secret)).first()


def record_heartbeat(
    db: Session, gateway: Gateway, report: GatewayHeartbeat
) -> GatewayHeartbeatResponse:
    """Guarda el estado que envía el gateway; responde cuándo volver y qué configuración tener."""
    _lock(db, gateway)
    now = _now()
    badge_before, devices_before = _badge(gateway, now)
    gateway.last_seen_at = now
    gateway.serial = report.serial or None
    gateway.model = report.model or None
    gateway.routeros_version = report.version or None
    gateway.agent_version = report.agent_version
    gateway.wan_address = report.wan_address or None
    gateway.uptime_seconds = report.uptime
    gateway.cpu_load = report.cpu_load
    gateway.free_memory = report.free_memory
    gateway.tunnel_peers = len(report.wireguard)
    handshakes = [p.last_handshake for p in report.wireguard if p.last_handshake is not None]
    gateway.tunnel_handshake_at = now - timedelta(seconds=min(handshakes)) if handshakes else None
    gateway_tunnel.record(gateway, report.wireguard)
    gateway_tunnel.record_up(gateway, tunnel(gateway, now) is GatewayTunnel.UP)
    gateway_config.record_report(gateway, report.config, report.config_error)
    devices = gateway.mockup.devices if gateway.mockup is not None else []
    checks = {c.ip: c.up for c in report.devices}
    for device in devices:
        if device.ip in checks:
            device.reachable = checks[device.ip]
            device.checked_at = now
    # Gateways dados de alta sin GATEWAY_SECRETS_KEY: reciben su contraseña al configurarla.
    gateway_admin.ensure_password(gateway)
    wanted = gateway_config.desired_version(gateway, api_url())
    if wanted is not None and report.config == wanted:
        gateway_admin.confirm(gateway)
    action = gateway_actions.take(gateway, now)
    if action is None and gateway_backups.due(gateway, now):
        action = GatewayAction.BACKUP
    interval = _send_interval(gateway)
    # La telemetría no emite eventos (ver app/events/screens.py): solo si cambia lo que se ve.
    badge_after, devices_after = _badge(gateway, now)
    if badge_after != badge_before:
        events.touch(db, gateway, "gateway.changed")
    if devices_after != devices_before and gateway.mockup_id is not None:
        events.touch(db, MockupDevice, "mockup.devices_changed", mockup_id=gateway.mockup_id)
    db.commit()
    return GatewayHeartbeatResponse(
        interval=interval,
        config=wanted,
        devices=[d.ip for d in devices],
        action=action,
    )


def record_backup(db: Session, gateway: Gateway, report: GatewayBackupReport, secret: str) -> None:
    _lock(db, gateway)
    gateway_backups.record(db, gateway, report.export, secret, _now())


def _backup_response(backup: GatewayBackup) -> GatewayBackupResponse:
    return GatewayBackupResponse(
        id=backup.id,
        created_at=backup.created_at,
        routeros_version=backup.routeros_version,
        size=len(backup.content.encode("utf-8")),
        manual_change=backup.manual_change,
        changed_sections=backup.changed_sections,
        reviewed_at=backup.reviewed_at,
        reviewed_by=full_name(backup.reviewed_by) if backup.reviewed_by else None,
    )


def list_backups(db: Session, gateway_id: str) -> list[GatewayBackupResponse]:
    return [_backup_response(b) for b in gateway_backups.list_for(db, gateway_id)]


def backup_file(db: Session, gateway_id: str, backup_id: str) -> tuple[str, str]:
    """Nombre de fichero y contenido de una copia."""
    backup, text = gateway_backups.content(db, gateway_id, backup_id)
    return f"{backup.gateway.name}-{backup.created_at:%Y%m%d-%H%M}.rsc", text


def backup_diff(db: Session, gateway_id: str, backup_id: str) -> str:
    return gateway_backups.diff(db, gateway_id, backup_id)


def review_backup(db: Session, gateway_id: str, backup_id: str, admin: User) -> GatewayBackupResponse:
    return _backup_response(gateway_backups.review(db, gateway_id, backup_id, admin))


def record_log(db: Session, gateway: Gateway, report: GatewayLogReport, secret: str) -> None:
    gateway_actions.record_log(gateway, report.lines, secret, _now())
    db.commit()


def config_script(gateway: Gateway) -> str:
    """Configuración que debe aplicar el gateway (incluye su clave privada WireGuard)."""
    return gateway_config.render(gateway, api_url())


def record_config_applied(db: Session, gateway: Gateway, applied: str) -> None:
    _lock(db, gateway)
    gateway_config.record_applied(db, gateway, applied)
