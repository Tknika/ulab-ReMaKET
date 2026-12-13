from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import Language, Role
from app.schemas.base import LooseEmail, StrongPassword


class LoginRequest(BaseModel):
    email: LooseEmail
    password: str

    model_config = {"extra": "forbid"}


class AuthUserResponse(BaseModel):
    id: str
    first_name: str
    last_name: str
    email: str
    role: Role
    locale: Language
    training_center_id: str | None
    training_center_name: str | None
    must_change_password: bool = False

    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    access_token: str
    user: AuthUserResponse


class ForgotPasswordRequest(BaseModel):
    email: LooseEmail

    model_config = {"extra": "forbid"}


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: StrongPassword

    model_config = {"extra": "forbid"}


class ImpersonationResponse(BaseModel):
    """Sesión de suplantación: token del usuario con ``act`` y caducidad corta."""

    access_token: str
    user: AuthUserResponse
    expires_at: datetime
    #: Solo lectura (la suplantación del profesorado): la API rechaza los cambios.
    read_only: bool
