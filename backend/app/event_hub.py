"""Reparto de los eventos en tiempo real a las conexiones de ``GET /events``.

La API escucha el canal de ``app.events`` con **una** conexión de PostgreSQL
dedicada (``LISTEN``, asíncrona con psycopg 3) y reparte cada evento a las
conexiones abiertas cuya audiencia coincide. Cada conexión tiene una cola
acotada:

- si un cliente va lento y su cola se llena, se vacía y recibe ``resync``
  (vuelve a pedir todo) en vez de bloquear al resto;
- si se pierde la conexión con PostgreSQL, se reconecta y todos los clientes
  reciben ``resync``: los eventos de mientras se han perdido.

La escucha arranca con la primera conexión. Al apagar la API (SIGTERM o
SIGINT), los streams se cierran solos para que uvicorn no tenga que esperar
a que caduquen; los navegadores se reconectan a la API nueva.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import signal
import threading
from dataclasses import dataclass, field

import psycopg
from sqlalchemy import make_url

from app.config import settings
from app.events import CHANNEL

logger = logging.getLogger(__name__)

#: Eventos que puede acumular una conexión antes de recibir ``resync``.
QUEUE_SIZE = 100
#: Conexiones abiertas a la vez por usuario (pestañas). Nunca por IP: el
#: alumnado de un centro sale por la misma IP pública.
MAX_STREAMS_PER_USER = 10
#: Sin notificaciones en este tiempo, se comprueba que la conexión sigue viva.
_IDLE_CHECK_SECONDS = 30
_RECONNECT_MAX_SECONDS = 30

RESYNC = {"type": "resync"}
#: Marca interna (no se envía): el stream debe terminar.
CLOSE = {"type": "close"}


class TooManyStreams(Exception):
    pass


@dataclass(eq=False)
class Subscriber:
    """Una conexión de ``GET /events``."""

    user_id: str
    audience: frozenset[str]
    queue: asyncio.Queue[dict] = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))
    #: ¿Ha estado escuchando sin cortes desde que se abrió? Si no, al
    #: (re)conectar con PostgreSQL recibe ``resync``.
    live: bool = False
    #: Hay un ``resync`` en la cola: lo que llegue hasta que lo lea ya va incluido.
    resyncing: bool = False
    closed: bool = False

    def put(self, event: dict) -> None:
        if self.resyncing or self.closed:
            return
        if event is RESYNC or self.queue.full():
            # Cliente lento (o eventos perdidos): lo pendiente ya no sirve,
            # que lo vuelva a pedir todo.
            while not self.queue.empty():
                self.queue.get_nowait()
            event, self.resyncing = RESYNC, True
        self.queue.put_nowait(event)

    def close(self) -> None:
        while not self.queue.empty():
            self.queue.get_nowait()
        self.queue.put_nowait(CLOSE)
        self.closed = True

    async def get(self) -> dict:
        event = await self.queue.get()
        if event is RESYNC:
            self.resyncing = False
        return event


def _conninfo() -> str:
    """URL de libpq a partir de la de SQLAlchemy (``postgresql+psycopg://``)."""
    url = make_url(settings.database_url).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


class EventHub:
    def __init__(self, conninfo: str | None = None) -> None:
        self._conninfo = conninfo
        self._subscribers: set[Subscriber] = set()
        self._task: asyncio.Task[None] | None = None
        self._listening = asyncio.Event()
        self._closing = False

    # ── Conexiones de los clientes ──────────────────────────────────────────

    def subscribe(self, user_id: str, audience: frozenset[str]) -> Subscriber:
        if sum(1 for s in self._subscribers if s.user_id == user_id) >= MAX_STREAMS_PER_USER:
            raise TooManyStreams
        self._ensure_started()
        subscriber = Subscriber(user_id, audience, live=self._listening.is_set())
        if self._closing:
            subscriber.close()
        self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        self._subscribers.discard(subscriber)

    async def wait_listening(self, timeout: float) -> bool:
        """Espera a que la escucha esté activa (para no perder los primeros eventos)."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._listening.wait(), timeout)
        return self._listening.is_set()

    # ── Reparto ─────────────────────────────────────────────────────────────

    def dispatch(self, payload: str) -> None:
        """Reparte un mensaje de ``pg_notify`` a quien esté en su audiencia."""
        try:
            message = json.loads(payload)
            event, audience = message["event"], frozenset(message["audience"])
        except (ValueError, KeyError, TypeError):
            logger.warning("Evento mal formado en %s: %.200s", CHANNEL, payload)
            return
        for subscriber in self._subscribers:
            if subscriber.audience & audience:
                subscriber.put(event)

    def _connected(self) -> None:
        for subscriber in self._subscribers:
            if not subscriber.live:
                subscriber.put(RESYNC)
                subscriber.live = True
        self._listening.set()

    def _disconnected(self) -> None:
        self._listening.clear()
        for subscriber in self._subscribers:
            subscriber.live = False

    # ── Escucha ─────────────────────────────────────────────────────────────

    def _ensure_started(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._listen_forever())

    async def _listen_forever(self) -> None:
        delay = 1.0
        while True:
            try:
                await self._listen()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - se reintenta siempre
                logger.warning("Escucha de eventos interrumpida (%s); reintento en %.0f s", exc, delay)
            self._disconnected()
            await asyncio.sleep(delay)
            delay = min(delay * 2, _RECONNECT_MAX_SECONDS)

    async def _listen(self) -> None:
        conninfo = self._conninfo or _conninfo()
        async with await psycopg.AsyncConnection.connect(conninfo, autocommit=True) as conn:
            await conn.execute(f"LISTEN {CHANNEL}")
            self._connected()
            while True:
                async for notify in conn.notifies(timeout=_IDLE_CHECK_SECONDS):
                    self.dispatch(notify.payload)
                await conn.execute("SELECT 1")  # una conexión caída falla aquí

    # ── Apagado ─────────────────────────────────────────────────────────────

    def close_all(self) -> None:
        """Termina todos los streams (al apagar la API)."""
        self._closing = True
        for subscriber in self._subscribers:
            subscriber.close()

    def close_streams_on_exit(self) -> None:
        """Al recibir SIGTERM o SIGINT, cierra los streams y deja seguir a uvicorn.

        uvicorn espera a que terminen las conexiones abiertas antes de apagarse
        (como mucho ``--timeout-graceful-shutdown``) y solo después avisa a la
        aplicación, así que hay que enterarse de la señal antes.
        """
        if threading.current_thread() is not threading.main_thread():
            return  # p. ej. en los tests: las señales solo se capturan en el hilo principal
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            previous = signal.getsignal(sig)
            if not callable(previous):
                continue

            def handler(signum: int, frame: object, previous=previous) -> None:
                loop.call_soon_threadsafe(self.close_all)
                previous(signum, frame)

            signal.signal(sig, handler)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self._disconnected()
        self._listening = asyncio.Event()  # la siguiente escucha puede ir en otro bucle
        self._closing = False


hub = EventHub()
