import enum


class Role(str, enum.Enum):
    ADMIN = "ADMIN"
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"


class Language(str, enum.Enum):
    EU = "EU"
    ES = "ES"
    EN = "EN"


class MaterialType(str, enum.Enum):
    PDF = "PDF"
    URL = "URL"
    VIDEO = "VIDEO"


class ResourceKind(str, enum.Enum):
    """Discrimina el tipo de recurso dentro de la tabla unificada de recursos."""

    MATERIAL = "MATERIAL"
    PRACTICE = "PRACTICE"
    EXAMPLE = "EXAMPLE"
    TEACHING_RESOURCE = "TEACHING_RESOURCE"


class ReservationStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class LinkedAccountStatus(str, enum.Enum):
    """Estado de la cuenta de un usuario en un sistema externo (IsardVDI)."""

    NEEDS_PASSWORD = "NEEDS_PASSWORD"  # falta la contraseña para crearla o sincronizarla
    LINKED = "LINKED"  # creada y con la misma contraseña que en Remaket
    ERROR = "ERROR"  # el sistema externo rechazó la última sincronización
    DISABLED = "DISABLED"  # el usuario ya no debe tener cuenta: desactivada


class DeploymentStatus(str, enum.Enum):
    """Ciclo de vida de la máquina virtual asociada a una reserva."""

    PENDING = "PENDING"  # reserva próxima; aún no se ha pedido la máquina
    PROVISIONING = "PROVISIONING"  # creada en IsardVDI; esperando a que arranque
    READY = "READY"  # arrancada; el alumno accede cuando llega su hora (access_notified_at)
    CLEANING = "CLEANING"  # hay que eliminarla de IsardVDI
    CLEANED = "CLEANED"  # eliminada (o no llegó a crearse)
    FAILED = "FAILED"  # no pudo prepararse; ver last_error
