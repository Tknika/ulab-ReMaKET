"""Configuración de la integración con IsardVDI.

Vive junto a la integración para que el resto de la aplicación no dependa de
ella. Todas las variables llevan el prefijo ``ISARD_``.

Hay dos grupos de variables:

- Conexión y credenciales (``ENABLED``, ``BASE_URL``, ``USERNAME``,
  ``PASSWORD``, ``PASSWORD_PRIVATE_KEY``…): solo las necesita el worker y viven
  en ``isard.env``, que la API no carga. Así, comprometer la API no da control
  sobre IsardVDI. La cuenta es **Manager** de la categoría de Remaket.
- Calendario, capacidad y cuentas vinculadas (``LEAD_MINUTES``,
  ``GRACE_MINUTES``, ``MAX_CONCURRENT_VMS``, ``LOGIN_URL``,
  ``PASSWORD_PUBLIC_KEY``): no son secretas y las usa también la API, así que
  viven en ``.env``.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class IsardSettings(BaseSettings):
    # ── Conexión (solo worker) ────────────────────────────────────────────
    # Si es False, el worker no crea ni gestiona ninguna máquina virtual.
    enabled: bool = False

    base_url: str = ""
    username: str = ""
    password: SecretStr = SecretStr("")
    category_id: str = "default"
    provider: str = "form"

    # TLS: ``ca_bundle`` (ruta a un CA propio) tiene prioridad sobre ``verify_tls``.
    verify_tls: bool = True
    ca_bundle: str = ""

    # Base pública con la que se construyen los enlaces de acceso. La URL que
    # devuelve IsardVDI depende del dominio configurado en esa instancia.
    public_url: str = ""

    timeout_seconds: float = 20.0

    # ── Ritmo del worker ──────────────────────────────────────────────────
    poll_interval_seconds: int = 10
    catalog_interval_seconds: int = 60
    # Repaso completo de grupos y cuentas (centros, maquetas, profesorado).
    directory_interval_seconds: int = 60
    sweep_interval_seconds: int = 600
    # Si una máquina no está lista pasado este tiempo desde el inicio de la
    # franja (o desde la reserva, si es posterior), se da por fallida.
    provision_timeout_minutes: int = 10
    # Tras este tiempo seguido sin poder hablar con IsardVDI se avisa a los
    # administradores (una vez por incidencia).
    outage_alert_minutes: int = 5

    # ── Calendario y capacidad (API y worker) ─────────────────────────────
    # La máquina se crea ``lead_minutes`` antes de la franja y el alumno puede
    # usarla desde entonces si la maqueta está libre; al acabar, la conserva
    # ``grace_minutes`` salvo que otro alumno tenga la maqueta reservada.
    lead_minutes: int = 15
    grace_minutes: int = 15
    # Máquinas simultáneas que admite IsardVDI (0 = sin límite). Se comprueba
    # al reservar; debe coincidir con la cuota de la categoría en IsardVDI.
    max_concurrent_vms: int = 0

    # ── Cuentas vinculadas ────────────────────────────────────────────────
    # Página de login de la categoría de Remaket, que se muestra en el perfil
    # (p. ej. https://isard.example.org/login/form/remaket).
    login_url: str = ""
    # Las contraseñas viajan de la API al worker cifradas con esta clave
    # pública (PEM en base64). Solo el worker tiene la privada. Sin clave, no
    # se sincronizan contraseñas.
    password_public_key: str = ""
    password_private_key: SecretStr = SecretStr("")

    model_config = {
        "env_prefix": "ISARD_",
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.username and self.password.get_secret_value())

    @property
    def insecure_tls(self) -> bool:
        return not self.verify_tls and not self.ca_bundle


@lru_cache
def get_isard_settings() -> IsardSettings:
    return IsardSettings()
