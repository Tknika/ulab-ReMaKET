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
    GatewayAdminPassword,
    GatewayAssignment,
    GatewayConfigApplied,
    GatewayEnrollmentResponse,
    GatewayHeartbeat,
    GatewayHeartbeatResponse,
    GatewayInput,
    GatewayIsardSetup,
    GatewayResponse,
    GatewayVpnConfInput,
)
from app.services import gateway_service

router = APIRouter()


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


def _calling_gateway(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> Gateway:
    scheme, _, secret = (authorization or "").partition(" ")
    gateway = (
        gateway_service.authenticate(db, secret.strip())
        if scheme.lower() == "bearer" and secret.strip()
        else None
    )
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
