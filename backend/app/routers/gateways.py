import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import get_db
from app.models import Gateway, User
from app.models.enums import Role
from app.schemas.gateway import (
    CenterGatewayResponse,
    GatewayActionInput,
    GatewayAdminPassword,
    GatewayAssignment,
    GatewayBackupReport,
    GatewayBackupResponse,
    GatewayConfigApplied,
    GatewayEnrollmentResponse,
    GatewayHeartbeat,
    GatewayHeartbeatResponse,
    GatewayInput,
    GatewayIsardSetup,
    GatewayLog,
    GatewayLogReport,
    GatewayResponse,
    GatewayVpnConfInput,
)
from app.services import gateway_service

router = APIRouter()

_BEARER = re.compile(r"Bearer ([A-Za-z0-9_-]+)")


# ─── Administración ───────────────────────────────────────────────────────────


@router.get("", response_model=list[GatewayResponse])
def list_gateways(
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[GatewayResponse]:
    return gateway_service.list_gateways(db)


@router.post("", response_model=GatewayEnrollmentResponse, status_code=201)
def create_gateway(
    dto: GatewayInput,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayEnrollmentResponse:
    return gateway_service.create_gateway(db, dto)


@router.patch("/{gateway_id}", response_model=GatewayResponse)
def update_gateway(
    gateway_id: str,
    dto: GatewayInput,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayResponse:
    return gateway_service.update_gateway(db, gateway_id, dto)


@router.post("/{gateway_id}/enrollment", response_model=GatewayEnrollmentResponse)
def renew_enrollment(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayEnrollmentResponse:
    """Genera un código de alta nuevo (invalida el anterior si no se había usado)."""
    return gateway_service.renew_enrollment(db, gateway_id)


@router.get("/{gateway_id}/isard", response_model=GatewayIsardSetup)
def get_isard_setup(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayIsardSetup:
    """Datos para crear la Remote VPN del gateway en IsardVDI y estado de la conexión."""
    return gateway_service.isard_setup(db, gateway_id)


@router.put("/{gateway_id}/isard/vpn", response_model=GatewayIsardSetup)
def upload_vpn_conf(
    gateway_id: str,
    dto: GatewayVpnConfInput,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayIsardSetup:
    """Guarda (cifrado) el .conf de la Remote VPN que ha creado un admin de IsardVDI."""
    return gateway_service.upload_vpn_conf(db, gateway_id, dto.conf)


@router.delete("/{gateway_id}/isard/vpn", response_model=GatewayIsardSetup)
def remove_vpn_conf(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayIsardSetup:
    """Olvida el .conf (p. ej. si se ha borrado la Remote VPN en IsardVDI)."""
    return gateway_service.remove_vpn_conf(db, gateway_id)


@router.post("/{gateway_id}/admin-password", response_model=GatewayAdminPassword)
def reveal_admin_password(
    gateway_id: str,
    response: Response,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayAdminPassword:
    """Contraseña del usuario admin del gateway. La consulta queda registrada."""
    response.headers["Cache-Control"] = "no-store"
    return gateway_service.reveal_admin_password(db, gateway_id, current_user)


@router.post("/{gateway_id}/admin-password/rotate", response_model=GatewayResponse)
def rotate_admin_password(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayResponse:
    """Genera otra contraseña; el gateway la aplica con su siguiente configuración."""
    return gateway_service.rotate_admin_password(db, gateway_id, current_user)


@router.post("/{gateway_id}/action", response_model=GatewayResponse)
def request_action(
    gateway_id: str,
    dto: GatewayActionInput,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayResponse:
    """Pide una acción remota; el gateway la recibe en su siguiente heartbeat."""
    return gateway_service.request_action(db, gateway_id, dto.action, current_user)


@router.delete("/{gateway_id}/action", response_model=GatewayResponse)
def cancel_action(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayResponse:
    """Anula la acción que aún no ha recogido el gateway."""
    return gateway_service.cancel_action(db, gateway_id)


@router.get("/{gateway_id}/log", response_model=GatewayLog)
def get_log(
    gateway_id: str,
    response: Response,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayLog:
    """Últimas líneas del registro que envió el gateway (se piden con ``send-log``)."""
    response.headers["Cache-Control"] = "no-store"
    return gateway_service.get_log(db, gateway_id)


@router.get("/{gateway_id}/backups", response_model=list[GatewayBackupResponse])
def list_backups(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[GatewayBackupResponse]:
    """Copias de la configuración del gateway, la más reciente primero."""
    return gateway_service.list_backups(db, gateway_id)


@router.get(
    "/{gateway_id}/backups/{backup_id}",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "Export de RouterOS"}},
)
def download_backup(
    gateway_id: str,
    backup_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    filename, text = gateway_service.backup_file(db, gateway_id, backup_id)
    return PlainTextResponse(
        text,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get(
    "/{gateway_id}/backups/{backup_id}/diff",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "Diff unificado"}},
)
def backup_diff(
    gateway_id: str,
    backup_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    """Cambios respecto a la copia anterior (vacío si es la primera)."""
    return PlainTextResponse(
        gateway_service.backup_diff(db, gateway_id, backup_id), headers={"Cache-Control": "no-store"}
    )


@router.post("/{gateway_id}/backups/{backup_id}/reviewed", response_model=GatewayBackupResponse)
def review_backup(
    gateway_id: str,
    backup_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> GatewayBackupResponse:
    """Da por revisado un cambio manual (deja de destacarse en la lista)."""
    return gateway_service.review_backup(db, gateway_id, backup_id, current_user)


@router.delete("/{gateway_id}", status_code=204)
def delete_gateway(
    gateway_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    gateway_service.delete_gateway(db, gateway_id)


# ─── Profesorado: gateways del centro ─────────────────────────────────────────


@router.get("/center", response_model=list[CenterGatewayResponse])
def list_center_gateways(
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[CenterGatewayResponse]:
    """Gateways asignados al centro del profesor, con su estado y su maqueta."""
    return gateway_service.list_for_center(db, current_user)


@router.put("/center/{gateway_id}/mockup", response_model=CenterGatewayResponse)
def assign_center_gateway(
    gateway_id: str,
    dto: GatewayAssignment,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> CenterGatewayResponse:
    """Asigna el gateway a una maqueta del centro (o lo deja libre con ``mockup_id`` nulo)."""
    return gateway_service.assign_from_center(db, gateway_id, dto.mockup_id, current_user)


# ─── Llamadas del gateway ─────────────────────────────────────────────────────


@router.get(
    "/enroll/{token}",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "Script de RouterOS"}},
)
def enroll(token: str, db: Session = Depends(get_db)) -> PlainTextResponse:
    """Script de alta para el gateway (lo descarga y lo ejecuta con ``/import``)."""
    return PlainTextResponse(gateway_service.enroll(db, token))


def _bearer(authorization: str | None) -> str:
    """El secreto de la cabecera. Formato estricto, el mismo que usa nginx para el
    límite por gateway (``frontend/nginx.conf``): una variante no da otro contador."""
    match = _BEARER.fullmatch(authorization or "")
    return match.group(1) if match else ""


def _calling_gateway(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> Gateway:
    secret = _bearer(authorization)
    gateway = gateway_service.authenticate(db, secret) if secret else None
    if gateway is None:
        # Con WWW-Authenticate, como pide HTTP (RouterOS lo registra si falta).
        raise HTTPException(
            status_code=401, detail="Gateway no reconocido", headers={"WWW-Authenticate": "Bearer"}
        )
    return gateway


@router.post("/heartbeat", response_model=GatewayHeartbeatResponse)
def heartbeat(
    report: GatewayHeartbeat,
    gateway: Gateway = Depends(_calling_gateway),
    db: Session = Depends(get_db),
) -> GatewayHeartbeatResponse:
    """Estado que envía el agente del gateway; responde la configuración que debe tener."""
    return gateway_service.record_heartbeat(db, gateway, report)


@router.get(
    "/config",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "Script de RouterOS"}},
)
def get_config(gateway: Gateway = Depends(_calling_gateway)) -> PlainTextResponse:
    """Configuración completa que debe aplicar el gateway que llama."""
    return PlainTextResponse(gateway_service.config_script(gateway))


@router.post("/config/applied", status_code=204)
def config_applied(
    dto: GatewayConfigApplied,
    gateway: Gateway = Depends(_calling_gateway),
    db: Session = Depends(get_db),
) -> None:
    """El gateway confirma que ha aplicado una versión y que sigue hablando con ReMaKET."""
    gateway_service.record_config_applied(db, gateway, dto.config)


@router.post("/log", status_code=204)
def send_log(
    report: GatewayLogReport,
    authorization: Annotated[str | None, Header()] = None,
    gateway: Gateway = Depends(_calling_gateway),
    db: Session = Depends(get_db),
) -> None:
    """Últimas líneas del registro del gateway, cuando la administración las pide."""
    gateway_service.record_log(db, gateway, report, _bearer(authorization))


@router.post("/backup", status_code=204)
def send_backup(
    report: GatewayBackupReport,
    authorization: Annotated[str | None, Header()] = None,
    gateway: Gateway = Depends(_calling_gateway),
    db: Session = Depends(get_db),
) -> None:
    """``/export`` del gateway (copia de la configuración), cuando ReMaKET lo pide."""
    gateway_service.record_backup(db, gateway, report, _bearer(authorization))
