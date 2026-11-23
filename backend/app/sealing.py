"""Cifrado de las contraseñas que viajan de la API al worker.

La API ve la contraseña de un usuario en claro solo un instante (alta, cambio,
restablecimiento, login). Para sincronizarla con una cuenta vinculada la cifra
con la **clave pública** del worker y la deja en la base de datos; solo el
worker tiene la clave privada. Así la API puede encolar contraseñas pero no
leerlas después, ni tiene credenciales del sistema vinculado.

RSA-OAEP con SHA-256. Las claves se guardan como PEM codificado en base64
(una línea, apta para ficheros .env); `scripts/init-env.sh` las genera.
"""

import base64

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_PADDING = padding.OAEP(
    mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None
)


class SealingError(Exception):
    """Clave ausente o mal formada, o texto cifrado que no corresponde a la clave."""


def _pem(encoded: str) -> bytes:
    try:
        return base64.b64decode(encoded.strip(), validate=True)
    except (ValueError, TypeError) as exc:
        raise SealingError("La clave no es PEM en base64") from exc


def seal(public_key: str, plaintext: str) -> str:
    try:
        key = serialization.load_pem_public_key(_pem(public_key))
    except (ValueError, TypeError) as exc:
        raise SealingError("Clave pública no válida") from exc
    if not isinstance(key, rsa.RSAPublicKey):
        raise SealingError("La clave pública debe ser RSA")
    return base64.b64encode(key.encrypt(plaintext.encode("utf-8"), _PADDING)).decode("ascii")


def unseal(private_key: str, sealed: str) -> str:
    try:
        key = serialization.load_pem_private_key(_pem(private_key), password=None)
    except (ValueError, TypeError) as exc:
        raise SealingError("Clave privada no válida") from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise SealingError("La clave privada debe ser RSA")
    try:
        return key.decrypt(base64.b64decode(sealed), _PADDING).decode("utf-8")
    except (ValueError, TypeError) as exc:
        raise SealingError("No se pudo descifrar con esta clave") from exc


def generate_keypair(bits: int = 3072) -> tuple[str, str]:
    """(pública, privada) en PEM base64. Para tests; en despliegue, init-env.sh."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return base64.b64encode(public).decode(), base64.b64encode(private).decode()
