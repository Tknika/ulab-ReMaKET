from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from jwt import InvalidTokenError  # Re-exportada: guards.py no depende de PyJWT.

from app.config import settings

#: Claims sin los que un token no es válido (PyJWT los exige al decodificar).
REQUIRED_CLAIMS = ["exp", "sub"]

#: Validez de un token de suplantación: corta, para que una sesión olvidada
#: caduque pronto («Volver a mi sesión» revoca el token, pero cerrar la pestaña no).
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
    #: Suplantación a la que pertenece el token (``jti``): la fila de
    #: ``impersonation_sessions`` donde se registran sus peticiones.
    session_id: str | None = None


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
    session_id: str | None = None,
) -> tuple[str, datetime]:
    """Como `create_access_token`, pero devuelve también la caducidad.

    Con ``session_id``, el token lleva ``jti`` = la suplantación que registra
    sus peticiones (``impersonation_sessions``).
    """
    ttl = expires_in_seconds if expires_in_seconds is not None else settings.jwt_expires_in_seconds
    expire = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    payload: dict = {"sub": subject, "exp": expire}
    if actor is not None:
        payload["act"] = {"sub": actor}
    if read_only:
        payload["scope"] = READ_SCOPE
    if session_id is not None:
        payload["jti"] = session_id
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expire


def decode_access_token(token: str) -> TokenClaims:
    """Decodifica un JWT de sesión.

    Lanza `InvalidTokenError` (de PyJWT, re-exportada aquí para no depender de la
    librería fuera de este módulo) si la firma no vale, si ha caducado, si le
    falta ``exp`` o ``sub`` o si algún claim está mal formado. Solo admite el
    algoritmo configurado (``JWT_ALGORITHM``, de la familia HS).
    """
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": REQUIRED_CLAIMS},
    )
    subject = payload["sub"]
    if not subject:
        raise InvalidTokenError("Token sin subject")
    actor: str | None = None
    if "act" in payload:
        act = payload["act"]
        actor = act.get("sub") if isinstance(act, dict) else None
        if not isinstance(actor, str) or not actor:
            raise InvalidTokenError("Claim 'act' mal formado")
    scope = payload.get("scope")
    if scope not in (None, READ_SCOPE):
        raise InvalidTokenError("Claim 'scope' desconocido")
    session_id = payload.get("jti")
    if session_id is not None and (not isinstance(session_id, str) or not session_id):
        raise InvalidTokenError("Claim 'jti' mal formado")
    return TokenClaims(
        subject=subject,
        actor=actor,
        expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc),
        read_only=scope == READ_SCOPE,
        session_id=session_id,
    )
