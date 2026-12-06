"""Registro de auditoría.

Va al log del contenedor (``docker compose logs api``) con el prefijo
``AUDIT``, separado del log de acceso de uvicorn. Hoy registra la suplantación
de usuarios: su inicio y su fin, y cada petición hecha mientras dura.
"""

import json
import logging

logger = logging.getLogger("remaket.audit")

# uvicorn solo configura sus propios loggers: sin esto, los INFO de la
# aplicación no saldrían en el log del contenedor.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s AUDIT %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _value(value: object) -> str:
    """El valor tal cual, o entre comillas y escapado si tiene espacios o
    caracteres de control: así nadie puede inyectar líneas ni campos falsos
    (p. ej. con un ``%0A`` en la ruta de la petición)."""
    text = str(value)
    if text and all(c.isprintable() and not c.isspace() and c != '"' for c in text):
        return text
    return json.dumps(text, ensure_ascii=False)


def audit(event: str, **fields: object) -> None:
    """Registra ``event`` con sus campos como ``clave=valor``."""
    details = " ".join(f"{key}={_value(value)}" for key, value in fields.items())
    logger.info("%s %s", event, details)
