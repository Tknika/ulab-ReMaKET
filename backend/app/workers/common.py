"""Piezas comunes de los workers: heartbeat para Docker y un único worker activo."""

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import Connection, Engine, text

logger = logging.getLogger("remaket.workers")


def touch(path: Path) -> None:
    """Toca el fichero de heartbeat; el healthcheck de Docker comprueba su edad."""
    try:
        path.touch()
    except OSError:  # pragma: no cover - sin /tmp escribible no hay healthcheck
        pass


def acquire_leadership(
    db_engine: Engine, stop: threading.Event, key: int, beat: Callable[[], None]
) -> Connection | None:
    """Espera hasta ser el único worker activo de su tipo (``key``).

    Devuelve la conexión que lo garantiza: el bloqueo de PostgreSQL
    (``pg_advisory_lock``) vive mientras siga abierta. En SQLite (tests) no
    hay bloqueo.
    """
    if db_engine.dialect.name != "postgresql":
        return None
    waiting_logged = False
    while not stop.is_set():
        try:
            conn = db_engine.connect()
            if conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar():
                conn.commit()
                logger.info("Bloqueo de worker obtenido")
                return conn
            conn.close()
            if not waiting_logged:
                logger.warning("Hay otro worker activo; este queda en espera")
                waiting_logged = True
        except Exception:  # noqa: BLE001 - la base de datos puede no estar lista aún
            logger.exception("No se pudo comprobar el bloqueo del worker")
        beat()
        stop.wait(30)
    return None


def leadership_alive(conn: Connection | None) -> bool:
    if conn is None:
        return True
    try:
        conn.execute(text("SELECT 1"))
        conn.commit()
        return True
    except Exception:  # noqa: BLE001
        logger.error("Se perdió la conexión que mantiene el bloqueo del worker")
        return False
