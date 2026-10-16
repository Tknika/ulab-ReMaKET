from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from app.config import settings


def create_access_token(subject: str) -> str:
    """Genera un JWT con 'sub' = user_id."""
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.jwt_expires_in_seconds)
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str:
    """Decodifica un JWT y devuelve el subject (user_id). Lanza JWTError si es inválido."""
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    subject: str | None = payload.get("sub")
    if subject is None:
        raise JWTError("Token sin subject")
    return subject
