from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.config import settings

#: Validez de un token de suplantación: corta, para que una sesión olvidada
#: caduque pronto (el token no se puede revocar antes, la sesión no tiene estado).
IMPERSONATION_TTL_SECONDS = 3600
#: Valor de ``scope`` en un token de solo lectura.
READ_SCOPE = "read"


@dataclass(frozen=True)
class TokenClaims:
    """Lo que la API usa de un JWT de sesión."""

    #: Usuario de la sesión (``sub``).
    subject: str
    #: Usuario que suplanta a ``subject`` (``act.sub``, RFC 8693), o None.
    actor: str | None
    expires_at: datetime
    #: Suplantación de solo lectura (``scope`` = ``"read"``): la API solo admite
    #: métodos que no cambian nada.
    read_only: bool = False


def create_access_token(
    subject: str,
    *,
    actor: str | None = None,
    read_only: bool = False,
    expires_in_seconds: int | None = None,
) -> str:
    """Genera un JWT con 'sub' = user_id.

    Con ``actor``, el token es de suplantación: ``act`` = {"sub": actor}; con
    ``read_only``, además, ``scope`` = ``"read"``.
    """
    return encode_access_token(
        subject, actor=actor, read_only=read_only, expires_in_seconds=expires_in_seconds
    )[0]


def encode_access_token(
    subject: str,
    *,
    actor: str | None = None,
    read_only: bool = False,
    expires_in_seconds: int | None = None,
) -> tuple[str, datetime]:
    """Como `create_access_token`, pero devuelve también la caducidad."""
    ttl = expires_in_seconds if expires_in_seconds is not None else settings.jwt_expires_in_seconds
    expire = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    payload: dict = {"sub": subject, "exp": expire}
    if actor is not None:
        payload["act"] = {"sub": actor}
    if read_only:
        payload["scope"] = READ_SCOPE
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expire


def decode_access_token(token: str) -> TokenClaims:
    """Decodifica un JWT de sesión. Lanza JWTError si es inválido o ha caducado."""
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise JWTError("Token sin subject")
    actor: str | None = None
    if "act" in payload:
        act = payload["act"]
        actor = act.get("sub") if isinstance(act, dict) else None
        if not isinstance(actor, str) or not actor:
            raise JWTError("Claim 'act' mal formado")
    scope = payload.get("scope")
    if scope not in (None, READ_SCOPE):
        raise JWTError("Claim 'scope' desconocido")
    exp = payload.get("exp")
    expires_at = datetime.fromtimestamp(exp, timezone.utc) if isinstance(exp, int | float) else None
    if expires_at is None:
        raise JWTError("Token sin caducidad")
    return TokenClaims(
        subject=subject, actor=actor, expires_at=expires_at, read_only=scope == READ_SCOPE
    )
