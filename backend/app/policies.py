"""Guards y políticas de dominio reutilizables.

Concentran los chequeos que antes estaban copiados en routers y services:
búsqueda con 404, unicidad de email/código y pertenencia al centro.
"""

from typing import TypeVar

from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import User

T = TypeVar("T")


def get_or_404(db: Session, model: type[T], entity_id: str, detail: str) -> T:
    """Devuelve la entidad o lanza NotFoundError."""
    entity = db.get(model, entity_id)
    if entity is None:
        raise NotFoundError(detail)
    return entity


def find_user_by_email(db: Session, email: str) -> User | None:
    """Busca un usuario por email normalizado (minúsculas)."""
    return db.query(User).filter(User.email == email.strip().lower()).first()


def ensure_email_available(
    db: Session,
    email: str,
    *,
    exclude_user_id: str | None = None,
    detail: str = "Ya existe un usuario con ese email",
) -> None:
    """Lanza ConflictError si el email ya está en uso por otro usuario."""
    existing = find_user_by_email(db, email)
    if existing is not None and existing.id != exclude_user_id:
        raise ConflictError(detail)


def ensure_same_center(user: User, other: User, detail: str = "Permisos insuficientes") -> None:
    """Lanza ForbiddenError si ambos usuarios no pertenecen al mismo centro."""
    if user.training_center_id != other.training_center_id:
        raise ForbiddenError(detail)
