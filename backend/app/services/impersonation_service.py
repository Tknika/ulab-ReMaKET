"""Suplantación: la administración o el profesorado entran en ReMaKET como otro usuario.

La sesión es un JWT sin estado, así que suplantar es emitir un token del
usuario elegido con el claim ``act`` = quien suplanta y caducidad corta
(`IMPERSONATION_TTL_SECONDS`). Quién puede suplantar a quién está en
`app.auth.impersonation`: la administración, a cualquiera que no sea
administrador; el profesorado, a los alumnos de su centro y en solo lectura
(``scope`` = ``"read"``: la API rechaza todo lo que no sea una lectura).

El resto de la API trata ese token como el del usuario, salvo las acciones que
afectan a su identidad (`app.auth.guards.forbid_impersonation`). El inicio, el
fin y cada petición quedan en el registro de auditoría (log ``AUDIT``) y en el
historial de la base de datos (`app.services.impersonation_history`), que
consulta la administración.

«Volver a mi sesión» anota el fin en el historial y, con ello, revoca el
token: deja de valer aunque no haya caducado. Si se cierra la pestaña sin
volver, el token vale hasta que caduca.
"""

from uuid import uuid4

from sqlalchemy.orm import Session

from app.audit import audit
from app.auth.guards import AuthContext
from app.auth.impersonation import impersonation_denied, is_read_only
from app.auth.jwt import IMPERSONATION_TTL_SECONDS, encode_access_token
from app.exceptions import ConflictError, ForbiddenError
from app.mappers import user_to_auth
from app.models import User
from app.policies import get_or_404
from app.schemas.auth import ImpersonationResponse
from app.services import impersonation_history


def ensure_can_impersonate(actor: User, target: User) -> None:
    """Lanza ForbiddenError si ``actor`` no puede suplantar a ``target``."""
    reason = impersonation_denied(actor, target)
    if reason is not None:
        raise ForbiddenError(reason)


def start(db: Session, ctx: AuthContext, user_id: str) -> ImpersonationResponse:
    if ctx.impersonated:
        raise ForbiddenError("Vuelve a tu sesión antes de actuar como otro usuario")
    target = get_or_404(db, User, user_id, "Usuario no encontrado")
    ensure_can_impersonate(ctx.user, target)
    if not target.is_active:
        raise ConflictError("El usuario está desactivado")
    read_only = is_read_only(ctx.user)
    session_id = str(uuid4())
    token, expires_at = encode_access_token(
        target.id,
        actor=ctx.user.id,
        read_only=read_only,
        expires_in_seconds=IMPERSONATION_TTL_SECONDS,
        session_id=session_id,
    )
    impersonation_history.open_session(
        db, session_id, ctx.user, target, read_only=read_only, expires_at=expires_at
    )
    db.commit()
    audit(
        "impersonation.start",
        session=session_id,
        actor=ctx.user.email,
        actor_role=ctx.user.role.value,
        user=target.email,
        role=target.role.value,
        scope="read" if read_only else "full",
        expires_at=expires_at.isoformat(timespec="seconds"),
    )
    return ImpersonationResponse(
        access_token=token,
        user=user_to_auth(target),
        expires_at=expires_at,
        read_only=read_only,
    )


def stop(db: Session, ctx: AuthContext) -> None:
    if ctx.impersonator is None:
        raise ConflictError("No estás actuando como otro usuario")
    audit(
        "impersonation.stop",
        session=ctx.impersonation_id,
        actor=ctx.impersonator.email,
        user=ctx.user.email,
    )
    impersonation_history.close_session(db, ctx.impersonation_id)
