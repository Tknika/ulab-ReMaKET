"""Quién puede suplantar a quién, y con qué alcance.

La regla se aplica dos veces: al emitir el token
(`app.services.impersonation_service.start`) y en cada petición que lo usa
(`app.auth.guards.get_auth_context`). Así, el token deja de valer en cuanto la
regla deja de cumplirse (p. ej. el alumno cambia de centro o el profesor pierde
el rol), sin esperar a que caduque.

- La administración puede suplantar a cualquier usuario que no sea
  administrador, con acceso completo.
- El profesorado solo puede suplantar a los alumnos de su propio centro, en solo
  lectura: ve lo que ve el alumno, pero no actúa en su nombre.
"""

from app.models import User
from app.models.enums import Role


def impersonation_denied(actor: User, target: User) -> str | None:
    """Motivo por el que ``actor`` no puede suplantar a ``target``, o None si puede."""
    if actor.role == Role.ADMIN:
        if target.role == Role.ADMIN:
            return "No se puede suplantar a otro administrador"
        return None
    if actor.role == Role.TEACHER:
        if target.role != Role.STUDENT:
            return "El profesorado solo puede actuar como sus alumnos"
        if actor.training_center_id is None or target.training_center_id != actor.training_center_id:
            return "El alumno no es de tu centro"
        return None
    return "Permisos insuficientes"


def is_read_only(actor: User) -> bool:
    """La suplantación de ``actor`` es de solo lectura (todos menos la administración)."""
    return actor.role != Role.ADMIN
