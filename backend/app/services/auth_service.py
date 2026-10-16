from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.auth.jwt import create_access_token
from app.config import settings
from app.mappers import user_to_auth
from app.models import User
from app.policies import find_user_by_email
from app.schemas.auth import AuthResponse

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = find_user_by_email(db, email)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def build_auth_response(user: User) -> AuthResponse:
    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=user_to_auth(user))


def request_password_reset(db: Session, email: str) -> None:
    """Genera el token de reset y envía el email si el usuario existe.

    No revela si el email está registrado: siempre termina sin error.
    """
    from app.services.email_service import send_password_reset_email
    from app.services.user_service import create_password_reset_token

    user = find_user_by_email(db, email)
    raw_token = create_password_reset_token(db, email)
    if raw_token is None or user is None:
        return
    locale = user.locale.value.lower()
    reset_url = f"{settings.web_url}/{locale}/reset-password?token={raw_token}"
    send_password_reset_email(email, reset_url, locale=user.locale.value)
