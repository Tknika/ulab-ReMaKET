"""Reglas del bus de eventos (app/events/): quién las carga y a qué workers van.

Las reglas se declaran por interesado, un módulo de ``app/events/`` cada uno.
Dos cosas fallarían sin ningún error en producción y se comprueban aquí:

- un proceso que publica sin todas las reglas (el evento no saldría);
- un worker que escucha un token sin reglas, o reglas para un worker que no
  escucha (nunca se despertaría, o se avisaría a nadie).
"""

import importlib
import inspect
import json
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import app.workers
from app import events

BACKEND = Path(__file__).resolve().parent.parent

WORKERS = [f"app.workers.{m.name}" for m in pkgutil.iter_modules(app.workers.__path__)]
#: Procesos que publican: la API y cada worker (los módulos que se ejecutan con
#: ``python -m``; ``common`` no es un proceso).
PROCESSES = [
    "app.main",
    *(w for w in WORKERS if 'if __name__ == "__main__":' in inspect.getsource(importlib.import_module(w))),
]


def _describe(rules: tuple[events.Rule, ...]) -> list[list]:
    """Lo que identifica una regla de un proceso a otro (las funciones no)."""
    described = [
        [
            r.model.__name__,
            r.event,
            list(r.keys),
            sorted(r.columns) if r.columns is not None else None,
            sorted(r.ignore),
            sorted(r.audience.tokens) if isinstance(r.audience, events.Fixed) else r.audience.__qualname__,
        ]
        for r in rules
    ]
    return sorted(described, key=json.dumps)


# El proceso hijo importa solo su punto de entrada y lee lo que ha quedado cargado,
# sin importar app.events por su cuenta.
_PROBE = """
import importlib, json, pkgutil, sys
importlib.import_module(sys.argv[1])
events = sys.modules.get("app.events")
if events is None:
    print(json.dumps(None))
    sys.exit()
subscribers = [m.name for m in pkgutil.iter_modules(events.__path__)]
missing = [s for s in subscribers if f"app.events.{s}" not in sys.modules]
from tests.test_event_rules import _describe  # ya comprobado lo que había cargado
print(json.dumps({"missing": missing, "rules": _describe(events.rules())}))
"""


@pytest.mark.parametrize("process", PROCESSES)
def test_todo_proceso_que_publica_carga_todas_las_reglas(process: str) -> None:
    """Basta con importar su punto de entrada para tener las reglas de todos los interesados."""
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, process],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=True,
    )
    loaded = json.loads(result.stdout.splitlines()[-1])
    assert loaded is not None, f"{process} no carga app.events: sus cambios no publicarían eventos"
    assert loaded["missing"] == [], f"app/events/__init__.py no importa {loaded['missing']}"
    assert loaded["rules"] == _describe(events.rules())


def _listening_workers() -> dict[str, str]:
    """Token con el que escucha cada worker (``EVENT_TOKEN`` en su módulo) → worker."""
    tokens: dict[str, str] = {}
    for name in WORKERS:
        module = importlib.import_module(name)
        token = getattr(module, "EVENT_TOKEN", None)
        if "Wakeup(" in inspect.getsource(module):
            assert token is not None, f"{name} escucha eventos sin declarar EVENT_TOKEN"
        if token is not None:
            tokens[token] = name
    return tokens


def test_reglas_de_workers_coinciden_con_los_workers_que_escuchan() -> None:
    """Cada worker que escucha tiene al menos una regla, y ninguna regla va a un worker que no escucha."""
    listening = _listening_workers()
    assert listening, "ningún worker escucha: si es a propósito, quitar también este test"
    addressed = {
        token
        for rule in events.rules()
        if isinstance(rule.audience, events.Fixed)
        for token in rule.audience.tokens
        if token.startswith("worker:")
    }
    without_rules = {t: w for t, w in listening.items() if t not in addressed}
    assert not without_rules, f"workers que escuchan sin ninguna regla: {without_rules}"
    nobody = addressed - listening.keys()
    assert not nobody, f"reglas para workers que no escuchan: {sorted(nobody)}"


def test_las_audiencias_dinamicas_no_van_a_workers() -> None:
    """El trabajo de un worker se declara con ``to(...)``, que es lo que ve el test anterior.

    Con un cambio sin datos, las audiencias que dependen del cambio solo dan las
    fijas (p. ej. ``admin``), nunca un ``worker:<nombre>``.
    """
    for rule in events.rules():
        if isinstance(rule.audience, events.Fixed):
            continue
        tokens = rule.audience(None, [])  # type: ignore[arg-type]
        assert not any(t.startswith("worker:") for t in tokens), rule
