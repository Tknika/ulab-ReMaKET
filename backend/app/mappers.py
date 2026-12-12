"""Mappers de entidades a schemas de respuesta.

Centralizan la conversión campo a campo que antes estaba escrita en varios
sitios (`auth_service.build_auth_response`, `user_service.get_me` y
`user_service._to_managed_response`), de modo que un cambio en el modelo
`User` se toca en un único lugar.
"""

from app.models import User
from app.schemas.auth import AuthUserResponse
from app.schemas.linked_account import LinkedAccountSummary
from app.schemas.user import ManagedUserResponse


def _center_name(user: User) -> str | None:
    return user.training_center.name if user.training_center else None


def user_to_auth(user: User) -> AuthUserResponse:
    """Convierte un `User` en la representación usada por /auth y /users/me."""
    return AuthUserResponse(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        role=user.role,
        locale=user.locale,
        training_center_id=user.training_center_id,
        training_center_name=_center_name(user),
        must_change_password=user.must_change_password,
    )


def user_to_managed(
    user: User, linked_accounts: list[LinkedAccountSummary] | None = None
) -> ManagedUserResponse:
    """Convierte un `User` en la representación de gestión (admin/profesor)."""
    return ManagedUserResponse(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        role=user.role,
        locale=user.locale,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        training_center_id=user.training_center_id,
        training_center_name=_center_name(user),
        created_at=user.created_at,
        linked_accounts=linked_accounts or [],
    )
