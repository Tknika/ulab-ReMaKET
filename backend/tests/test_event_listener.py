"""Escucha del bus de eventos (app/event_listener.py): lectura de los mensajes y
espera de los workers (``Wakeup``) contra PostgreSQL real.

Los eventos se publican desde otra sesión, confirmada de verdad, como lo haría
la API; ``db_session`` nunca confirma, así que su ``pg_notify`` no saldría.
"""

import json
import threading
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager

import psycopg
import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import event_listener, events
from app.event_listener import Message, Wakeup, parse
from app.events import CHANNEL

ME = events.worker("prueba")
DEBOUNCE = 0.2


def _dsn(engine: Engine) -> str:
    return event_listener.conninfo(engine.url.render_as_string(hide_password=False))


class Notifier:
    """Publica eventos en el canal desde su propia sesión."""

    def __init__(self, dsn: str) -> None:
        self.conn = psycopg.connect(dsn, autocommit=True)

    def __call__(self, *audiences: str, event_type: str = "x.changed") -> None:
        for audience in audiences:
            payload = json.dumps({"event": {"type": event_type}, "audience": [audience]})
            self.conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, payload))


@pytest.fixture()
def notify(db_engine: Engine) -> Generator[Notifier, None, None]:
    notifier = Notifier(_dsn(db_engine))
    yield notifier
    notifier.conn.close()


@pytest.fixture()
def wakeup(db_engine: Engine) -> Generator[Wakeup, None, None]:
    w = Wakeup(_dsn(db_engine), {ME}, debounce=DEBOUNCE)
    w.listen()
    yield w
    w.close()


@pytest.fixture()
def engine(db_engine: Engine) -> Generator[Engine, None, None]:
    engine = create_engine(db_engine.url, poolclass=NullPool)
    yield engine
    engine.dispose()


def _timed(fn: Callable[[], bool]) -> tuple[bool, float]:
    start = time.monotonic()
    result = fn()
    return result, time.monotonic() - start


@contextmanager
def _origin(token: str | None) -> Iterator[None]:
    events.set_origin(token)
    try:
        yield
    finally:
        events.set_origin(None)


# ── Mensajes ──────────────────────────────────────────────────────────────────


def test_parse_y_destinatarios() -> None:
    message = parse(json.dumps({"event": {"type": "a.changed", "a_id": "1"}, "audience": ["admin", ME]}))
    assert message == Message({"type": "a.changed", "a_id": "1"}, frozenset({"admin", ME}))
    assert message.reaches({ME}) and message.reaches({"admin", "user:1"})
    assert not message.reaches({"user:1"})


@pytest.mark.parametrize(
    "payload", ["no es json", "{}", '{"event": {}, "audience": []}', '{"event": 1, "audience": []}']
)
def test_parse_descarta_lo_mal_formado(payload: str, caplog: pytest.LogCaptureFixture) -> None:
    assert parse(payload) is None
    assert "Evento mal formado" in caplog.text


# ── Wakeup ────────────────────────────────────────────────────────────────────


class TestWakeup:
    def test_un_evento_para_el_adelanta_la_vuelta(self, wakeup: Wakeup, notify: Notifier) -> None:
        notify(ME)
        woken, elapsed = _timed(lambda: wakeup.wait(10, threading.Event()))
        assert woken
        assert elapsed < 2

    def test_sin_eventos_espera_el_intervalo(self, wakeup: Wakeup) -> None:
        woken, elapsed = _timed(lambda: wakeup.wait(0.5, threading.Event()))
        assert not woken
        assert elapsed >= 0.5

    def test_una_rafaga_produce_una_sola_vuelta(self, wakeup: Wakeup, notify: Notifier) -> None:
        notify(*[ME] * 5)
        assert wakeup.wait(10, threading.Event())
        # La ráfaga se ha consumido entera: la siguiente espera llega al intervalo.
        assert not wakeup.wait(0.5, threading.Event())

    def test_los_eventos_para_otros_no_despiertan(self, wakeup: Wakeup, notify: Notifier) -> None:
        notify("admin", "user:1", events.worker("otro"))
        assert not wakeup.wait(0.5, threading.Event())

    def test_sin_despertar_durante_una_incidencia(self, wakeup: Wakeup, notify: Notifier) -> None:
        notify(ME)
        woken, elapsed = _timed(lambda: wakeup.wait(0.5, threading.Event(), wake=False))
        assert not woken
        assert elapsed >= 0.5

    def test_stop_corta_la_espera(self, wakeup: Wakeup) -> None:
        stop = threading.Event()
        threading.Timer(0.2, stop.set).start()
        woken, elapsed = _timed(lambda: wakeup.wait(30, stop))
        assert not woken
        assert elapsed < 3

    def test_al_perder_la_conexion_se_reconecta_y_da_una_vuelta(
        self, wakeup: Wakeup, notify: Notifier, engine: Engine
    ) -> None:
        assert wakeup._conn is not None
        pid = wakeup._conn.info.backend_pid
        with engine.connect() as conn:
            conn.execute(text("SELECT pg_terminate_backend(:p)"), {"p": pid})
        # Lo publicado mientras no escuchaba se ha perdido: vuelta enseguida.
        woken, elapsed = _timed(lambda: wakeup.wait(10, threading.Event()))
        assert woken and elapsed < 2
        assert wakeup._conn is not None and wakeup._conn.info.backend_pid != pid
        # Y sigue escuchando.
        notify(ME)
        assert wakeup.wait(10, threading.Event())

    def test_sin_postgresql_espera_el_intervalo(self) -> None:
        w = Wakeup("postgresql://nadie@127.0.0.1:1/x?connect_timeout=1", {ME})
        w.listen()
        assert not w.listening
        woken, elapsed = _timed(lambda: w.wait(0.5, threading.Event()))
        assert not woken and elapsed >= 0.5


# ── De punta a punta: RULES → pg_notify → Wakeup ──────────────────────────────


class TestIsardWorker:
    @pytest.fixture()
    def isard(self, db_engine: Engine) -> Generator[Wakeup, None, None]:
        w = Wakeup(_dsn(db_engine), {events.ISARD_WORKER}, debounce=DEBOUNCE)
        w.listen()
        yield w
        w.close()

    def _queue_password(self, race_engine: Engine, user_id: str, sealed: str) -> None:
        from app.models import PasswordOutbox

        with Session(race_engine) as db:
            row = db.query(PasswordOutbox).filter_by(user_id=user_id).one_or_none()
            if row is None:
                db.add(PasswordOutbox(user_id=user_id, provider="isard", sealed=sealed))
            else:
                row.sealed = sealed
            db.commit()

    def test_una_contrasena_en_cola_le_despierta(self, isard: Wakeup, race_engine: Engine, race_teacher: str) -> None:
        self._queue_password(race_engine, race_teacher, "sellada-1")
        assert isard.wait(10, threading.Event())

    def test_sus_propios_cambios_no_le_despiertan(
        self, isard: Wakeup, race_engine: Engine, race_teacher: str
    ) -> None:
        with _origin(events.ISARD_WORKER):
            self._queue_password(race_engine, race_teacher, "sellada-1")
        assert not isard.wait(0.5, threading.Event())
        # Otro proceso (la API) sí.
        self._queue_password(race_engine, race_teacher, "sellada-2")
        assert isard.wait(10, threading.Event())

    def test_lo_que_solo_ve_el_usuario_no_le_despierta(
        self, isard: Wakeup, race_engine: Engine, race_teacher: str
    ) -> None:
        from app.models import LinkedAccount

        with Session(race_engine) as db:
            db.add(LinkedAccount(user_id=race_teacher, provider="isard"))
            db.commit()
        assert not isard.wait(0.5, threading.Event())
