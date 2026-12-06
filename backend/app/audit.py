"""Registro de auditoría.

Va al log del contenedor (``docker compose logs api``) con el prefijo
``AUDIT``, separado del log de acceso de uvicorn. Hoy registra la suplantación
de usuarios: su inicio y su fin, y cada petición hecha mientras dura.
"""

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


def audit(event: str, **fields: object) -> None:
    """Registra ``event`` con sus campos como ``clave=valor``."""
    details = " ".join(f"{key}={value}" for key, value in fields.items())
    logger.info("%s %s", event, details)
