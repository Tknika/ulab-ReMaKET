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
