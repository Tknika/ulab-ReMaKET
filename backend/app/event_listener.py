"""Escuchar el bus de eventos en tiempo real (lo publica ``app.events``).

Todo proceso que escucha el canal pasa por aquí: la conexión (``LISTEN``), la
lectura del mensaje y a quién va. Cada uno escucha a sus destinatarios, como
*tokens* de audiencia: la API, a los de cada navegador (``app.event_hub``); un
worker, el suyo (``events.worker("<nombre>")``), con ``Wakeup``.

Una notificación no se guarda: lo publicado mientras un proceso no escucha se
pierde. Por eso quien escucha, al (re)conectar, lo vuelve a mirar todo (la
API manda ``resync`` a los navegadores; un worker da una vuelta).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import psycopg
from sqlalchemy import make_url

from app.config import settings
from app.events import CHANNEL

logger = logging.getLogger(__name__)

_LISTEN = f"LISTEN {CHANNEL}"


@dataclass(frozen=True)
class Message:
    """Un mensaje del canal: el evento (tipo e ids) y sus destinatarios."""

    event: dict[str, str]
    audience: frozenset[str]

    def reaches(self, tokens: Iterable[str]) -> bool:
        return not self.audience.isdisjoint(tokens)


def parse(payload: str) -> Message | None:
    """Lee un mensaje de ``pg_notify``; ``None`` (y un aviso en el log) si está mal formado."""
    try:
        message = json.loads(payload)
        event, audience = message["event"], frozenset(message["audience"])
        event["type"]  # noqa: B018 - todo evento tiene tipo
    except (ValueError, KeyError, TypeError):
        logger.warning("Evento mal formado en %s: %.200s", CHANNEL, payload)
        return None
    return Message(event, audience)


def conninfo(url: str | None = None) -> str:
    """URL de libpq (``postgresql://``) a partir de la de SQLAlchemy.

    Para escuchar hace falta una conexión directa de psycopg, fuera del pool.
    Por defecto, la de la aplicación (``DATABASE_URL``).
    """
    sa_url = make_url(url or settings.database_url).set(drivername="postgresql")
    return sa_url.render_as_string(hide_password=False)


def connect(dsn: str) -> psycopg.Connection:
    """Conexión síncrona que ya escucha el canal."""
    conn = psycopg.connect(dsn, autocommit=True)
    try:
        conn.execute(_LISTEN)
    except BaseException:
        conn.close()
        raise
    return conn


async def aconnect(dsn: str) -> psycopg.AsyncConnection:
    """Conexión asíncrona que ya escucha el canal (la de la API)."""
    conn = await psycopg.AsyncConnection.connect(dsn, autocommit=True)
    try:
        await conn.execute(_LISTEN)
    except BaseException:
        await conn.close()
        raise
    return conn


# ── Workers ───────────────────────────────────────────────────────────────────

#: Tras el primer evento se espera este tiempo a que lleguen más: una ráfaga
#: (p. ej. un alta de alumnado con sus reservas) produce una sola vuelta.
WAKE_DEBOUNCE_SECONDS = 1.0
#: Cada cuánto se comprueba ``stop`` mientras se espera: una señal no
#: interrumpe la espera de psycopg.
_STOP_CHECK_SECONDS = 1.0


class Wakeup:
    """Espera a que venza el intervalo de un worker **o** a un evento para él.

    Le despiertan los mensajes con alguno de sus ``tokens`` en la audiencia
    (``events.worker("<nombre>")``); qué cambios los llevan lo declaran las reglas
    de ``app/events/`` (``<nombre>_worker.py``).
    Un proceso nunca recibe sus propios eventos (``events.set_origin``).

    - Agrupa las ráfagas: tras el primer evento espera ``debounce`` segundos.
    - Empieza a escuchar con ``listen`` y deja de hacerlo con ``close`` (p. ej.
      al perder el bloqueo de líder: un worker en espera no escucha).
    - Si la conexión se cae, se vuelve a abrir en la siguiente espera; mientras
      no se puede, se espera el intervalo entero, como sin eventos.
    - Al volver a conectar se han podido perder eventos: esa espera termina al
      momento, para que una vuelta lo recoja todo.
    """

    def __init__(
        self,
        dsn: str,
        tokens: Iterable[str],
        *,
        debounce: float = WAKE_DEBOUNCE_SECONDS,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.dsn = dsn
        self.tokens = frozenset(tokens)
        self.debounce = debounce
        self.monotonic = monotonic
        self._conn: psycopg.Connection | None = None

    @property
    def listening(self) -> bool:
        return self._conn is not None

    def listen(self) -> None:
        """Empieza a escuchar si no lo hace ya.

        Antes de cada vuelta: así, lo que cambie mientras dura despierta la
        siguiente.
        """
        if self._conn is None:
            self._connect()

    def wait(self, timeout: float, stop: threading.Event, *, wake: bool = True) -> bool:
        """Espera como mucho ``timeout`` segundos. ¿Ha despertado un evento?

        Con ``wake=False`` los eventos no adelantan la vuelta (p. ej. mientras
        IsardVDI no responde, para no insistir), pero se consumen igual.
        """
        deadline = self.monotonic() + timeout
        if not self._alive() and self._connect() and wake:
            return True
        woken_at: float | None = None
        while not stop.is_set():
            now = self.monotonic()
            until = deadline if woken_at is None else min(deadline, woken_at + self.debounce)
            if now >= until:
                break
            step = min(until - now, _STOP_CHECK_SECONDS)
            if self._conn is None:
                stop.wait(step)
                continue
            if self._receive(step) and wake and woken_at is None:
                woken_at = self.monotonic()
        return woken_at is not None

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except psycopg.Error:  # pragma: no cover - ya estaba caída
                pass
            self._conn = None

    def _alive(self) -> bool:
        """¿Sigue viva la conexión? Una caída sin aviso solo se ve al usarla."""
        if self._conn is None:
            return False
        try:
            self._conn.execute("SELECT 1")  # lo que llegue mientras, queda para ``notifies``
            return True
        except psycopg.Error as exc:
            logger.warning("Se perdió la escucha de eventos (%s)", exc)
            self.close()
            return False

    def _connect(self) -> bool:
        try:
            self._conn = connect(self.dsn)
        except psycopg.Error as exc:
            logger.warning("No se pudo escuchar los eventos (%s); se sigue con el intervalo", exc)
            return False
        logger.info("Escuchando eventos en %s", CHANNEL)
        return True

    def _receive(self, timeout: float) -> bool:
        """Lee notificaciones durante ``timeout`` o hasta la primera. ¿Alguna es para él?"""
        assert self._conn is not None
        for_me = False
        try:
            for notify in self._conn.notifies(timeout=timeout, stop_after=1):
                message = parse(notify.payload)
                for_me |= message is not None and message.reaches(self.tokens)
        except psycopg.Error as exc:
            logger.warning("Se perdió la escucha de eventos (%s)", exc)
            self.close()
        return for_me
