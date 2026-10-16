from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.api_key import verify_server_api_key
from app.dependencies import get_db
from app.schemas.server_hooks import (
    CheckReservationResponse,
    SendVmEmailRequest,
    SendVmEmailResponse,
)
from app.services import server_hook_service

# Todos los endpoints de este router requieren autenticación mediante API key de servidor
router = APIRouter(dependencies=[Depends(verify_server_api_key)])


@router.get(
    "/check-reservation/{mockup_id}",
    response_model=CheckReservationResponse,
    summary="Comprueba si hay una reserva en los próximos 15 min para la maqueta dada",
)
def check_reservation(
    mockup_id: str,
    db: Session = Depends(get_db),
) -> CheckReservationResponse:
    return server_hook_service.check_upcoming_reservation(db, mockup_id)


@router.post(
    "/send-vm-email",
    response_model=SendVmEmailResponse,
    summary="Envía el email de acceso a la VM al alumno con reserva activa",
)
def send_vm_email(
    dto: SendVmEmailRequest,
    db: Session = Depends(get_db),
) -> SendVmEmailResponse:
    return server_hook_service.send_vm_access_email(db, dto)
