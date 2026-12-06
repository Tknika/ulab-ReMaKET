"""Suplantación: un administrador entra en ReMaKET como otro usuario.

La sesión es un JWT sin estado, así que suplantar es emitir un token del
usuario elegido con el claim ``act`` = administrador y caducidad corta
(`IMPERSONATION_TTL_SECONDS`). El resto de la API trata ese token como el del
usuario, salvo las acciones que afectan a su identidad
(`app.auth.guards.forbid_impersonation`). El inicio, el fin y cada petición
quedan en el registro de auditoría.

El token no se puede revocar: «Volver a mi sesión» solo registra el fin y la
web lo descarta; si se pierde, deja de valer al caducar.
"""

from sqlalchemy.orm import Session

from app.audit import audit
from app.auth.guards import AuthContext
from app.auth.jwt import IMPERSONATION_TTL_SECONDS, encode_access_token
from app.exceptions import ConflictError, ForbiddenError
from app.mappers import user_to_auth
from app.models import User
from app.models.enums import Role
from app.policies import get_or_404
from app.schemas.auth import ImpersonationResponse


def ensure_can_impersonate(actor: User, target: User) -> None:
    """Lanza ForbiddenError si ``actor`` no puede suplantar a ``target``."""
    if actor.role != Role.ADMIN:
        raise ForbiddenError("Permisos insuficientes")
    if target.role == Role.ADMIN:
        raise ForbiddenError("No se puede suplantar a otro administrador")


def start(db: Session, ctx: AuthContext, user_id: str) -> ImpersonationResponse:
    if ctx.impersonated:
        raise ForbiddenError("Vuelve a tu sesión antes de actuar como otro usuario")
    target = get_or_404(db, User, user_id, "Usuario no encontrado")
    ensure_can_impersonate(ctx.user, target)
    if not target.is_active:
        raise ConflictError("El usuario está desactivado")
    token, expires_at = encode_access_token(
        target.id, actor=ctx.user.id, expires_in_seconds=IMPERSONATION_TTL_SECONDS
    )
    audit(
        "impersonation.start",
        actor=ctx.user.email,
        user=target.email,
        role=target.role.value,
        expires_at=expires_at.isoformat(timespec="seconds"),
    )
    return ImpersonationResponse(access_token=token, user=user_to_auth(target), expires_at=expires_at)


def stop(ctx: AuthContext) -> None:
    if ctx.impersonator is None:
        raise ConflictError("No estás actuando como otro usuario")
    audit("impersonation.stop", actor=ctx.impersonator.email, user=ctx.user.email)
