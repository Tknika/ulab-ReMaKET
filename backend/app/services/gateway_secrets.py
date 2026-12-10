"""Cifrado de los secretos de los gateways con ``GATEWAY_SECRETS_KEY`` (Fernet).

Lo usan la configuración WireGuard de la Remote VPN de cada gateway y la
contraseña de su usuario ``admin``. Solo la API tiene la clave: los cifra al
recibirlos o generarlos y los descifra para enviárselos al gateway (o, la
contraseña, para mostrársela a la administración).
"""

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings
from app.exceptions import ServiceUnavailableError


def _fernet() -> Fernet:
    if not settings.gateway_secrets_key:
        raise ServiceUnavailableError(
            "Falta GATEWAY_SECRETS_KEY: sin ella no se pueden guardar los secretos de los gateways"
        )
    try:
        return Fernet(settings.gateway_secrets_key.encode())
    except (ValueError, TypeError):
        raise ServiceUnavailableError("GATEWAY_SECRETS_KEY no es una clave Fernet válida") from None


def configured() -> bool:
    try:
        _fernet()
    except ServiceUnavailableError:
        return False
    return True


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ServiceUnavailableError(
            "No se puede descifrar: GATEWAY_SECRETS_KEY no es la clave con la que se cifró"
        ) from None
