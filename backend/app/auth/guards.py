from dataclasses import dataclass
from datetime import datetime

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.audit import audit
from app.auth.jwt import decode_access_token
from app.dependencies import get_db
from app.models import User
from app.models.enums import Role

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


@dataclass(frozen=True)
class AuthContext:
    """Sesión de la petición: el usuario y, si se le suplanta, quién lo hace."""

    user: User
    impersonator: User | None = None
    #: Caducidad del token de la petición.
    expires_at: datetime | None = None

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
    except JWTError:
        raise credentials_error

    user = db.get(User, claims.subject)
    if user is None or not user.is_active:
        raise credentials_error
    if claims.actor is None:
        return AuthContext(user=user, expires_at=claims.expires_at)

    # Token de suplantación: deja de valer en cuanto quien suplanta ya no
    # podría emitirlo (desactivado, sin rol de administrador…) o el usuario
    # suplantado pasa a ser administrador.
    impersonator = db.get(User, claims.actor)
    if (
        impersonator is None
        or not impersonator.is_active
        or impersonator.role != Role.ADMIN
        or user.role == Role.ADMIN
    ):
        raise credentials_error
    audit(
        "impersonation.request",
        actor=impersonator.email,
        user=user.email,
        method=request.method,
        path=request.url.path,
    )
    return AuthContext(user=user, impersonator=impersonator, expires_at=claims.expires_at)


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
