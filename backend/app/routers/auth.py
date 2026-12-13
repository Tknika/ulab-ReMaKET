from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.guards import AuthContext, allowed_read_only, get_auth_context, require_role
from app.dependencies import get_db
from app.models.enums import Role
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    ImpersonationResponse,
    LoginRequest,
    ResetPasswordRequest,
)
from app.services import impersonation_service, linked_accounts, user_service
from app.services.auth_service import authenticate_user, build_auth_response, request_password_reset
from app.services.notifications import notify_password_reset

router = APIRouter()


@router.post("/login", response_model=AuthResponse)
def login(dto: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = authenticate_user(db, dto.email, dto.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Credenciales no válidas")
    # Quien aún no tiene la cuenta de IsardVDI sincronizada la vincula ahora.
    linked_accounts.on_login(db, user, dto.password)
    return build_auth_response(user)


@router.post("/forgot-password", status_code=204)
def forgot_password(
    dto: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    # Siempre 204, y el correo se envía después de responder: ni un fallo del
    # envío ni lo que tarda revelan si el email está registrado.
    mail = request_password_reset(db, dto.email)
    if mail is not None:
        background_tasks.add_task(notify_password_reset, mail.to, mail.reset_url, mail.locale)


@router.post("/reset-password", status_code=204)
def reset_password(dto: ResetPasswordRequest, db: Session = Depends(get_db)) -> None:
    user_service.reset_password_with_token(db, dto.token, dto.new_password)


# ─── Suplantación (administración y profesorado) ──────────────────────────────

@router.post(
    "/impersonate/{user_id}",
    response_model=ImpersonationResponse,
    dependencies=[Depends(require_role(Role.ADMIN, Role.TEACHER))],
)
def impersonate(
    user_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ImpersonationResponse:
    """Token para actuar como otro usuario durante 1 h.

    La administración, como cualquiera que no sea administrador; el profesorado,
    solo como los alumnos de su centro y en solo lectura.
    """
    return impersonation_service.start(db, ctx, user_id)


@router.delete("/impersonate", status_code=204)
@allowed_read_only
def stop_impersonation(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> None:
    """Registra el fin de la suplantación y revoca su token; se llama con el token suplantado."""
    impersonation_service.stop(db, ctx)
