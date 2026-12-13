"""Worker de retención: borra los datos que ya no se deben conservar.

Se ejecuta como proceso independiente de la API (servicio ``retention-worker``)::

    python -m app.workers.retention

Cada hora (``INTERVAL_SECONDS``) borra el historial de suplantaciones de más
de ``IMPERSONATION_RETENTION_DAYS`` días
(`app.services.impersonation_history.purge`). No habla con ningún sistema
externo, así que no carga más credenciales que las de la base de datos. Borrar
es idempotente: no necesita bloqueo aunque haya dos a la vez. No escucha
eventos: lo que borra depende de la hora, no de cambios en la base de datos.
"""

import logging
import signal
import threading
from pathlib import Path

from app.database import SessionLocal
from app.services import impersonation_history
from app.workers import common

logger = logging.getLogger("remaket.retention")

#: Fichero que se toca en cada vuelta; el healthcheck de Docker comprueba su edad.
HEARTBEAT = Path("/tmp/remaket-retention-worker.heartbeat")  # noqa: S108 - /tmp del contenedor
#: Cada cuánto se revisa: la retención se cuenta en días, así que basta con una
#: vez por hora (y al arrancar).
INTERVAL_SECONDS = 3600


def tick() -> None:
    """Una vuelta: borra lo caducado (un fallo no detiene el worker)."""
    try:
        with SessionLocal() as db:
            deleted = impersonation_history.purge(db)
        if deleted:
            logger.info("Borradas %s suplantaciones del historial (retención cumplida)", deleted)
    except Exception:
        logger.exception("Fallo al aplicar la retención")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    logger.info("Retención iniciada (cada %ss)", INTERVAL_SECONDS)
    while not stop.is_set():
        common.touch(HEARTBEAT)
        tick()
        stop.wait(INTERVAL_SECONDS)
    logger.info("Retención detenida")


if __name__ == "__main__":
    main()
