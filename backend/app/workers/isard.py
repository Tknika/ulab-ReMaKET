"""Worker de IsardVDI: máquinas de las reservas, catálogo y cuentas.

Se ejecuta como proceso independiente de la API (servicio ``isard-worker``)::

    python -m app.workers.isard

Es el único proceso con credenciales de IsardVDI. En cada vuelta:

- copia el catálogo de plantillas a la base de datos (cada
  ``ISARD_CATALOG_INTERVAL_SECONDS``), que es de donde lo lee la API;
- sincroniza grupos y cuentas de IsardVDI con centros, maquetas y usuarios de
  Remaket (``isard_directory``): lo urgente en cada vuelta y un repaso completo
  cada ``ISARD_DIRECTORY_INTERVAL_SECONDS``;
- ejecuta el ciclo de conciliación de las máquinas (``deployment_service``);
- barre las máquinas huérfanas (cada ``ISARD_SWEEP_INTERVAL_SECONDS``).

Si IsardVDI no responde o rechaza las credenciales, espera cada vez más entre
intentos (sin bombardear el login) y, si la incidencia dura más de
``ISARD_OUTAGE_ALERT_MINUTES``, avisa a la administración una vez; también
avisa cuando se recupera.

**Cuándo da una vuelta.** Cada ``ISARD_POLL_INTERVAL_SECONDS`` y, además, en
cuanto la API cambia algo que le toca: escucha el bus de eventos en tiempo real
(``app.event_listener``, el mismo canal que la API) y le despiertan los
mensajes para ``worker:isard`` (``EVENT_TOKEN``). Qué cambios los llevan
(contraseñas en cola, reservas, maquetas con plantilla, gateways por
sincronizar) lo declara ``app/events/isard_worker.py``. Así una contraseña de IsardVDI pasa a «Vinculada»
en uno o dos segundos, sin esperar al intervalo, que queda como red de
seguridad por si se perdiera un aviso.

- Una ráfaga de eventos (varios en un segundo) produce una sola vuelta.
- Sus propios cambios no le avisan (``events.set_origin``): si no, cada
  máquina que avanza le daría otra vuelta.
- Mientras IsardVDI no responde, los eventos no adelantan la vuelta: se
  respeta la espera creciente entre intentos.
- Al empezar a escuchar, o al volver a hacerlo tras perder la conexión con
  PostgreSQL, da una vuelta enseguida, por si se ha perdido algún evento.

Solo un worker trabaja a la vez: se coordina con un bloqueo de PostgreSQL
(``pg_advisory_lock``), así que lanzar dos por error no duplica máquinas. El
que espera el bloqueo no escucha eventos; empieza a hacerlo al obtenerlo.

Si ``ISARD_ENABLED`` no está activo, se queda inactivo (para no reiniciarse en
bucle bajo un supervisor) sin tocar IsardVDI.
"""

import logging
import signal
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session

from app import event_listener, events
from app.database import SessionLocal, engine
from app.integrations.isard import (
    GLOBAL_FAILURES,
    IsardClient,
    IsardError,
    IsardSettings,
    get_isard_settings,
)
from app.services import deployment_service, isard_directory, notifications
from app.workers import common

logger = logging.getLogger("remaket.isard_worker")

#: Fichero que se toca en cada vuelta; el healthcheck de Docker comprueba su edad.
HEARTBEAT = Path("/tmp/remaket-isard-worker.heartbeat")
#: Identificador del bloqueo de PostgreSQL que garantiza un único worker activo.
LOCK_KEY = 0x52454D414B4554  # "REMAKET"
_MAX_BACKOFF_SECONDS = 300
#: Lo que escucha del bus de eventos (y lo que no se avisa a sí mismo). Sus
#: reglas están en ``app/events/isard_worker.py``.
EVENT_TOKEN = events.ISARD_WORKER

SessionFactory = Callable[[], AbstractContextManager[Session]]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def heartbeat() -> None:
    common.touch(HEARTBEAT)


class Worker:
    """Estado del worker entre vueltas: temporizadores e incidencia en curso."""

    def __init__(
        self,
        session_factory: SessionFactory,
        client: IsardClient,
        settings: IsardSettings,
        *,
        clock: Callable[[], datetime] = _utcnow,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.session_factory = session_factory
        self.client = client
        self.settings = settings
        self.clock = clock
        self.monotonic = monotonic
        self._last_catalog: float | None = None
        self._last_directory: float | None = None
        self._last_sweep: float | None = None
        self.outage_since: datetime | None = None
        self._outage_alerted = False
        self._consecutive_failures = 0

    @property
    def wakeable(self) -> bool:
        """¿Pueden los eventos adelantar la vuelta? No durante una incidencia."""
        return self.outage_since is None

    def _due(self, last: float | None, interval: int) -> bool:
        return last is None or self.monotonic() - last >= interval

    def tick(self) -> float:
        """Una vuelta completa. Devuelve los segundos hasta la siguiente.

        Nunca propaga errores: el worker debe seguir vivo.
        """
        try:
            with self.session_factory() as db:
                now = self.clock()
                # Durante una incidencia el catálogo hace de sonda: sin él, una
                # vuelta sin máquinas que tocar parecería una recuperación.
                if self.outage_since is not None or self._due(
                    self._last_catalog, self.settings.catalog_interval_seconds
                ):
                    self._sync_catalog(db, now)
                self._sync_directory(db, now)
                deployment_service.run_cycle(db, self.client, self.settings, now)
                if self._due(self._last_sweep, self.settings.sweep_interval_seconds):
                    removed = deployment_service.sweep_orphans(db, self.client, self.settings, now)
                    self._last_sweep = self.monotonic()
                    if removed:
                        logger.warning("Barrido: %s máquinas huérfanas eliminadas", removed)
        except GLOBAL_FAILURES as exc:
            return self._on_outage(exc)
        except Exception:  # noqa: BLE001
            logger.exception("Fallo en el ciclo del worker; se reintentará")
            return self.settings.poll_interval_seconds
        self._on_success()
        return self.settings.poll_interval_seconds

    def _sync_directory(self, db: Session, now: datetime) -> None:
        full = self._due(self._last_directory, self.settings.directory_interval_seconds)
        if full:
            self._last_directory = self.monotonic()
        elif not isard_directory.directory_needs_attention(db, self.client, self.settings, now):
            return
        isard_directory.sync_directory(db, self.client, self.settings, now, full=full)

    def _sync_catalog(self, db: Session, now: datetime) -> None:
        self._last_catalog = self.monotonic()
        try:
            count = deployment_service.sync_catalog(db, self.client, self.settings, now)
        except GLOBAL_FAILURES:
            raise
        except IsardError as exc:
            db.rollback()
            logger.warning("No se pudo actualizar el catálogo de plantillas: %s", exc)
            return
        logger.debug("Catálogo de plantillas actualizado: %s", count)

    # ── Incidencias ───────────────────────────────────────────────────────

    def _on_outage(self, exc: Exception) -> float:
        now = self.clock()
        if self.outage_since is None:
            self.outage_since = now
            logger.error("IsardVDI no disponible: %s", exc)
        self._consecutive_failures += 1
        alert_after = self.settings.outage_alert_minutes * 60
        if not self._outage_alerted and (now - self.outage_since).total_seconds() >= alert_after:
            self._outage_alerted = True
            self._notify(available=False, detail=str(exc))
        delay = self.settings.poll_interval_seconds * 2 ** min(self._consecutive_failures, 5)
        return min(delay, _MAX_BACKOFF_SECONDS)

    def _on_success(self) -> None:
        if self.outage_since is not None:
            logger.info("IsardVDI vuelve a responder")
            if self._outage_alerted:
                self._notify(available=True)
        self.outage_since = None
        self._outage_alerted = False
        self._consecutive_failures = 0

    def _notify(self, *, available: bool, detail: str | None = None) -> None:
        assert self.outage_since is not None
        try:
            with self.session_factory() as db:
                notifications.notify_isard_status(
                    db, available=available, since=self.outage_since, detail=detail
                )
        except Exception:  # noqa: BLE001 - el aviso no debe tumbar el worker
            logger.exception("No se pudo avisar del estado de IsardVDI")


# ── Proceso ───────────────────────────────────────────────────────────────────


def acquire_leadership(db_engine: Engine, stop: threading.Event) -> Connection | None:
    """Espera hasta ser el único worker de IsardVDI activo (ver ``common``)."""
    return common.acquire_leadership(db_engine, stop, LOCK_KEY, heartbeat)


leadership_alive = common.leadership_alive


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # httpx registra cada petición en INFO; no aporta y llena el log.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = get_isard_settings()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    if not settings.enabled:
        logger.info("ISARD_ENABLED no está activo: el worker permanece inactivo")
        while not stop.is_set():
            heartbeat()
            stop.wait(30)
        return
    if not settings.configured:
        logger.error("Faltan ISARD_BASE_URL, ISARD_USERNAME o ISARD_PASSWORD")
        raise SystemExit(1)
    if settings.insecure_tls:
        logger.warning(
            "ISARD_VERIFY_TLS=false: no se verifica el certificado de IsardVDI. "
            "Usa ISARD_CA_BUNDLE con el CA propio; no lo desactives en producción."
        )

    client = IsardClient(settings)
    worker = Worker(SessionLocal, client, settings)
    events.set_origin(EVENT_TOKEN)
    wakeup = event_listener.Wakeup(event_listener.conninfo(), {EVENT_TOKEN})
    try:
        run(worker, wakeup, engine, stop)
    finally:
        client.close()
        logger.info("Worker detenido")


def run(worker: Worker, wakeup: event_listener.Wakeup, db_engine: Engine, stop: threading.Event) -> None:
    """Bucle del worker: vuelta, espera (intervalo o evento) y vuelta, mientras sea líder."""
    lock = acquire_leadership(db_engine, stop)
    logger.info(
        "Worker iniciado (ciclo cada %ss o al llegar un evento)", worker.settings.poll_interval_seconds
    )
    try:
        while not stop.is_set():
            if not leadership_alive(lock):
                wakeup.close()  # el que espera el bloqueo no escucha
                lock = acquire_leadership(db_engine, stop)
                continue
            heartbeat()
            wakeup.listen()  # antes de la vuelta: lo que cambie mientras, despierta la siguiente
            delay = worker.tick()
            wakeup.wait(delay, stop, wake=worker.wakeable)
    finally:
        wakeup.close()
        if lock is not None:
            lock.close()


if __name__ == "__main__":
    main()
