import enum


class Role(enum.StrEnum):
    ADMIN = "ADMIN"
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"


class Language(enum.StrEnum):
    EU = "EU"
    ES = "ES"
    EN = "EN"


class MaterialType(enum.StrEnum):
    PDF = "PDF"
    URL = "URL"
    VIDEO = "VIDEO"


class ResourceKind(enum.StrEnum):
    """Discrimina el tipo de recurso dentro de la tabla unificada de recursos."""

    MATERIAL = "MATERIAL"
    PRACTICE = "PRACTICE"
    EXAMPLE = "EXAMPLE"
    TEACHING_RESOURCE = "TEACHING_RESOURCE"


class ReservationStatus(enum.StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class LinkedAccountStatus(enum.StrEnum):
    """Estado de la cuenta de un usuario en un sistema externo (IsardVDI)."""

    NEEDS_PASSWORD = "NEEDS_PASSWORD"  # noqa: S105 - falta la contraseña para crearla o sincronizarla
    LINKED = "LINKED"  # creada y con la misma contraseña que en Remaket
    ERROR = "ERROR"  # el sistema externo rechazó la última sincronización
    DISABLED = "DISABLED"  # el usuario ya no debe tener cuenta: desactivada


class DeploymentStatus(enum.StrEnum):
    """Ciclo de vida de la máquina virtual asociada a una reserva."""

    PENDING = "PENDING"  # reserva próxima; aún no se ha pedido la máquina
    PROVISIONING = "PROVISIONING"  # creada en IsardVDI; esperando a que arranque
    READY = "READY"  # arrancada; el alumno accede cuando llega su hora (access_notified_at)
    CLEANING = "CLEANING"  # hay que eliminarla de IsardVDI
    CLEANED = "CLEANED"  # eliminada (o no llegó a crearse)
    FAILED = "FAILED"  # no pudo prepararse; ver last_error
