from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings

# Prefijos de URL de PostgreSQL sin driver (o con psycopg2) que SQLAlchemy
# asociaría a psycopg2. El backend usa psycopg 3 (``postgresql+psycopg://``).
_POSTGRES_SCHEMES = ("postgresql://", "postgres://", "postgresql+psycopg2://")


def sqlalchemy_database_url(url: str) -> str:
    """Devuelve la URL con el dialecto de psycopg 3 para SQLAlchemy.

    Los ``.env`` existentes usan ``postgresql://``, que en SQLAlchemy apunta a
    psycopg2; así no hay que tocarlos. Otros dialectos y URL que ya indican
    ``postgresql+psycopg://`` se devuelven sin cambios.
    """
    for scheme in _POSTGRES_SCHEMES:
        if url.startswith(scheme):
            return "postgresql+psycopg://" + url[len(scheme) :]
    return url


class Settings(BaseSettings):
    # Base de datos
    database_url: str = "postgresql://postgres:postgres@localhost:5432/remaket"

    # JWT
    # Solo para desarrollo: 65 bytes, para que PyJWT no avise (InsecureKeyLengthWarning)
    # con ningún algoritmo HS (HS512 pide 64). Producción usa el de init-env.sh.
    jwt_secret: str = "change-me-in-production-with-a-random-secret-of-at-least-64-bytes"  # noqa: S105
    # Solo la familia HS: la clave es un secreto compartido. Otro valor (RS256,
    # none…) hace fallar el arranque.
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_expires_in_seconds: int = 86400

    # API
    api_port: int = 4004
    # Versión desplegada: el commit con el que se construyeron las imágenes
    # (build arg REMAKET_VERSION, ver docs/DESPLIEGUE.md). La web la compara con
    # la de su bundle para avisar de que hay una versión nueva. Sin build, "dev".
    remaket_version: str = "dev"
    web_url: str = "http://localhost:3003"

    # SMTP
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = "no-reply@remaket.local"
    # Plazo de toda la conversación SMTP (conexión, TLS, autenticación y envío).
    # El correo se envía dentro de la petición de la API y del ciclo de los
    # workers: un relay que no responde no debe bloquearlos.
    smtp_timeout_seconds: float = 10

    # Almacenamiento S3 (Garage)
    s3_endpoint: str = "localhost"
    s3_port: int = 3900
    # Sin valor por defecto: un secreto público sería válido en cualquier Garage
    # mal configurado. Los genera `make env` y docker-compose.yml no arranca sin
    # ellos; vacíos, cada operación con ficheros responde 503 (storage_service).
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "remaket"
    s3_region: str = "garage"

    # Upload
    max_upload_size_mb: int = 50

    # Seed demo
    default_admin_email: str = "admin@remaket.local"
    default_admin_password: str = "ChangeMe123!"  # noqa: S105 - usuarios demo del seed
    default_teacher_email: str = "teacher@remaket.local"
    default_teacher_password: str = "ChangeMe123!"  # noqa: S105 - usuarios demo del seed
    default_student_email: str = "student@remaket.local"
    default_student_password: str = "ChangeMe123!"  # noqa: S105 - usuarios demo del seed

    # Gateways de las maquetas (MikroTik)
    # URL de la API tal como la ven los gateways (vacía: ``{web_url}/api``). En
    # desarrollo con CHR en QEMU, p. ej. ``http://10.0.2.2:3003/api``.
    gateway_api_url: str = ""
    # Cada cuánto envía el gateway su estado; sin noticias en tres intervalos,
    # se considera desconectado.
    gateway_heartbeat_seconds: int = 60
    # Validez del código de alta de un gateway.
    gateway_enrollment_hours: int = 72
    # Pool del que se asigna a cada gateway su subred publicada (la que ve
    # IsardVDI). Debe quedar dentro de WG_MAIN_NET de IsardVDI y fuera de sus
    # redes de usuarios, hipervisores y escritorios: así las VM reciben la ruta
    # por DHCP sin tocar las plantillas.
    gateway_published_pool: str = "10.3.0.0/16"
    gateway_published_prefix: int = 24
    # Redes de IsardVDI (WG_MAIN_NET): la red local de una maqueta no puede
    # solaparse con ellas.
    gateway_isard_network: str = "10.0.0.0/14"
    # Avisos (gateway-monitor-worker): cada cuánto se revisan los gateways.
    gateway_monitor_interval_seconds: int = 60
    # Copias de la configuración: cada cuánto se pide el /export a cada gateway
    # (solo se guarda si ha cambiado) y cuántas copias se conservan por gateway.
    gateway_backup_minutes: int = 60
    gateway_backup_keep: int = 30
    # Redes (separadas por comas) desde las que se puede administrar un gateway
    # por la red del centro (ether1). Vacío: solo desde la LAN de la maqueta,
    # como la configuración de fábrica de MikroTik.
    gateway_management_networks: str = ""
    # Clave Fernet con la que la API cifra los secretos de los gateways (la
    # configuración WireGuard de su Remote VPN). La genera `make env`.
    gateway_secrets_key: str = ""

    # Copias de seguridad del servidor (las hace scripts/backup.sh fuera de la
    # aplicación, que solo las registra): horas que puede tener la última copia
    # correcta antes de que la pantalla de copias avise. Con una copia diaria,
    # 26 deja margen al retraso aleatorio del temporizador.
    backup_max_age_hours: int = 26

    # Historial de suplantaciones: días que se conserva cada una (con sus
    # peticiones) desde su inicio. Lo más antiguo lo borra retention-worker.
    impersonation_retention_days: int = 365

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3(cls, value: str) -> str:
        return sqlalchemy_database_url(value)

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
