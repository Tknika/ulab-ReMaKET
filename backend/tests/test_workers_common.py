"""Un único worker activo de cada tipo (bloqueo consultivo de PostgreSQL)."""

import threading
from collections.abc import Generator

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import NullPool

from app.workers.common import acquire_leadership, leadership_alive

KEY = 0x54455354  # "TEST"


@pytest.fixture()
def engine(db_engine: Engine) -> Generator[Engine, None, None]:
    # Sin pool: al cerrar una conexión se cierra su sesión de PostgreSQL y con
    # ella el bloqueo (con pool, la conexión volvería al pool con el bloqueo).
    engine = create_engine(db_engine.url, poolclass=NullPool)
    yield engine
    engine.dispose()


def test_only_one_worker_holds_the_lock(engine: Engine) -> None:
    stop = threading.Event()
    first = acquire_leadership(engine, stop, KEY, beat=lambda: None)
    assert first is not None
    assert leadership_alive(first)

    beats: list[int] = []

    def beat_and_stop() -> None:
        beats.append(1)
        stop.set()

    # El segundo espera (late el heartbeat) mientras el primero tenga el bloqueo.
    assert acquire_leadership(engine, stop, KEY, beat=beat_and_stop) is None
    assert beats == [1]

    # Al cerrarse la conexión del primero, el bloqueo queda libre.
    first.close()
    assert not leadership_alive(first)
    stop.clear()
    second = acquire_leadership(engine, stop, KEY, beat=lambda: None)
    assert second is not None
    second.close()
