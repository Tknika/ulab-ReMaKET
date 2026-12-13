"""Worker de vigilancia de los gateways: avisos por correo.

Se ejecuta como proceso independiente de la API (servicio
``gateway-monitor-worker``)::

    python -m app.workers.gateway_monitor

Cada ``GATEWAY_MONITOR_INTERVAL_SECONDS`` revisa los gateways y envía los
avisos que toquen (``app/services/gateway_alerts.py``). No habla con ningún
sistema externo salvo el correo, así que no carga más credenciales que las
de la base de datos y el SMTP. Solo trabaja uno a la vez (bloqueo de
PostgreSQL), para no enviar avisos repetidos.
"""

import logging
import signal
import threading
from pathlib import Path

from app.config import settings
from app.database import SessionLocal, engine
from app.services import gateway_alerts
from app.workers import common

logger = logging.getLogger("remaket.gateway_monitor")

#: Fichero que se toca en cada vuelta; el healthcheck de Docker comprueba su edad.
HEARTBEAT = Path("/tmp/remaket-gateway-monitor-worker.heartbeat")  # noqa: S108 - /tmp del contenedor
#: Identificador del bloqueo de PostgreSQL (distinto del de isard-worker).
LOCK_KEY = 0x52454D474D4F4E  # "REMGMON"


def heartbeat() -> None:
    common.touch(HEARTBEAT)


def tick() -> None:
    """Una vuelta: revisa los gateways (un fallo no detiene el worker)."""
    try:
        with SessionLocal() as db:
            gateway_alerts.check_all(db)
    except Exception:
        logger.exception("Fallo al revisar los gateways")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    interval = max(15, settings.gateway_monitor_interval_seconds)
    lock = common.acquire_leadership(engine, stop, LOCK_KEY, heartbeat)
    logger.info("Vigilancia de gateways iniciada (cada %ss)", interval)
    try:
        while not stop.is_set():
            if not common.leadership_alive(lock):
                lock = common.acquire_leadership(engine, stop, LOCK_KEY, heartbeat)
                continue
            heartbeat()
            tick()
            stop.wait(interval)
    finally:
        if lock is not None:
            lock.close()
        logger.info("Vigilancia de gateways detenida")


if __name__ == "__main__":
    main()
