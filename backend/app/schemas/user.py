from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import Language, Role
from app.schemas.base import LooseEmail, StrongPassword
from app.schemas.linked_account import LinkedAccountSummary


class UpdateProfileRequest(BaseModel):
    first_name: str
    last_name: str
    locale: Language

    model_config = {"extra": "forbid"}


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: StrongPassword

    model_config = {"extra": "forbid"}


class CreateManagedUserRequest(BaseModel):
    first_name: str
    last_name: str
    email: LooseEmail
    password: StrongPassword
    locale: Language
    training_center_id: str | None = None

    model_config = {"extra": "forbid"}


class ManagedUserAdminRequest(BaseModel):
    first_name: str
    last_name: str
    email: LooseEmail
    password: StrongPassword
    role: Role
    locale: Language
    training_center_id: str | None = None
    is_active: bool = True

    model_config = {"extra": "forbid"}


class UpdateManagedUserRequest(BaseModel):
    first_name: str
    last_name: str
    email: LooseEmail
    role: Role
    locale: Language
    training_center_id: str | None = None
    is_active: bool

    model_config = {"extra": "forbid"}


class ChangeUserPasswordRequest(BaseModel):
    new_password: StrongPassword
    force_change_password: bool = False

    model_config = {"extra": "forbid"}


class ForceChangePasswordRequest(BaseModel):
    new_password: StrongPassword

    model_config = {"extra": "forbid"}


class ManagedUserResponse(BaseModel):
    id: str
    first_name: str
    last_name: str
    email: str
    role: Role
    locale: Language
    is_active: bool
    must_change_password: bool = False
    training_center_id: str | None
    training_center_name: str | None
    created_at: datetime
    # Sus cuentas en sistemas externos (hoy, IsardVDI); vacía si no tiene.
    linked_accounts: list[LinkedAccountSummary] = []

    model_config = ConfigDict(from_attributes=True)


class ImportStudentsCsvRequest(BaseModel):
    csv_content: str
    default_locale: Language = Language.ES

    model_config = {"extra": "forbid"}


class ImportStudentsCsvResult(BaseModel):
    created_count: int
    skipped_count: int
    created_users: list[ManagedUserResponse]
    skipped_emails: list[str]
