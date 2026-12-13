from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TypeVar

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.audit import audit
from app.auth.impersonation import impersonation_denied, is_read_only
from app.auth.jwt import InvalidTokenError, decode_access_token
from app.dependencies import get_db
from app.models import User
from app.models.enums import Role
from app.services import impersonation_history

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

#: Métodos que admite una suplantación de solo lectura.
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_Endpoint = TypeVar("_Endpoint", bound=Callable)


def allowed_read_only(endpoint: _Endpoint) -> _Endpoint:
    """Marca un endpoint que no es de lectura pero que admite una suplantación de
    solo lectura (p. ej. «Volver a mi sesión»). Va debajo del decorador de la ruta."""
    endpoint.allowed_read_only = True  # type: ignore[attr-defined]
    return endpoint


@dataclass(frozen=True)
class AuthContext:
    """Sesión de la petición: el usuario y, si se le suplanta, quién lo hace."""

    user: User
    impersonator: User | None = None
    #: Caducidad del token de la petición.
    expires_at: datetime | None = None
    #: Suplantación de solo lectura (la del profesorado).
    read_only: bool = False
    #: Fila de ``impersonation_sessions`` de la suplantación (``jti`` del token).
    impersonation_id: str | None = None

    @property
    def impersonated(self) -> bool:
        return self.impersonator is not None


def get_auth_context(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    credentials_error = HTTPException(
        status_code=401,
        detail="Credenciales no válidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = decode_access_token(token)
    except InvalidTokenError:
        raise credentials_error from None

    user = db.get(User, claims.subject)
    if user is None or not user.is_active:
        raise credentials_error
    if claims.actor is None:
        return AuthContext(user=user, expires_at=claims.expires_at)

    # Token de suplantación: deja de valer en cuanto quien suplanta ya no
    # podría emitirlo (desactivado, sin el rol, de otro centro…), si el token
    # no tiene el alcance que le corresponde o si no está en el historial.
    impersonator = db.get(User, claims.actor)
    if (
        impersonator is None
        or not impersonator.is_active
        or impersonation_denied(impersonator, user) is not None
        or (is_read_only(impersonator) and not claims.read_only)
        or not impersonation_history.record_request(
            db, claims.session_id, impersonator, user, request.method, request.url.path
        )
    ):
        raise credentials_error
    audit(
        "impersonation.request",
        session=claims.session_id,
        actor=impersonator.email,
        user=user.email,
        method=request.method,
        path=request.url.path,
    )
    if claims.read_only and request.method not in READ_METHODS and not _allows_read_only(request):
        raise HTTPException(
            status_code=403,
            detail="Solo lectura: no puedes hacer cambios mientras actúas como otro usuario",
        )
    return AuthContext(
        user=user,
        impersonator=impersonator,
        expires_at=claims.expires_at,
        read_only=claims.read_only,
        impersonation_id=claims.session_id,
    )


def _allows_read_only(request: Request) -> bool:
    route = request.scope.get("route")
    return bool(getattr(getattr(route, "endpoint", None), "allowed_read_only", False))


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


def forbid_impersonation(ctx: AuthContext = Depends(get_auth_context)) -> User:
    """Como `get_current_user`, pero rechaza la petición si es suplantada.

    Para las acciones que afectan a la identidad del usuario (contraseña,
    cuentas vinculadas): solo puede hacerlas el propio usuario.
    """
    if ctx.impersonated:
        raise HTTPException(
            status_code=403,
            detail="No disponible mientras actúas como otro usuario",
        )
    return ctx.user


def require_role(*roles: Role):
    """Devuelve una dependencia FastAPI que verifica que el usuario tenga uno de los roles dados."""

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Permisos insuficientes")
        return current_user

    return dependency
