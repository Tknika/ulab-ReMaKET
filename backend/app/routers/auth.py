from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.guards import AuthContext, get_auth_context, require_role
from app.dependencies import get_db
from app.models.enums import Role
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    ImpersonationResponse,
    LoginRequest,
    ResetPasswordRequest,
)
from app.services.auth_service import authenticate_user, build_auth_response, request_password_reset
from app.services import impersonation_service, linked_accounts, user_service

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
def forgot_password(dto: ForgotPasswordRequest, db: Session = Depends(get_db)) -> None:
    request_password_reset(db, dto.email)
    # Siempre 204 para no revelar si el email existe


@router.post("/reset-password", status_code=204)
def reset_password(dto: ResetPasswordRequest, db: Session = Depends(get_db)) -> None:
    user_service.reset_password_with_token(db, dto.token, dto.new_password)


# ─── Suplantación (solo administración) ───────────────────────────────────────

@router.post(
    "/impersonate/{user_id}",
    response_model=ImpersonationResponse,
    dependencies=[Depends(require_role(Role.ADMIN))],
)
def impersonate(
    user_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ImpersonationResponse:
    """Token para actuar como otro usuario (nunca otro administrador) durante 1 h."""
    return impersonation_service.start(db, ctx, user_id)


@router.delete("/impersonate", status_code=204)
def stop_impersonation(ctx: AuthContext = Depends(get_auth_context)) -> None:
    """Registra el fin de la suplantación; se llama con el token suplantado."""
    impersonation_service.stop(ctx)
