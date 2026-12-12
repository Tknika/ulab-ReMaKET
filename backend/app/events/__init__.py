"""Bus de eventos en tiempo real: qué cambios se avisan y a quién.

Un evento solo avisa: lleva un tipo y unos ids (``{"type": "gateway.changed",
"gateway_id": "…"}``), nunca datos. La pantalla que lo recibe vuelve a pedir
los suyos a su endpoint REST, así que los permisos siguen en un único sitio.

**Dónde se declara cada evento.** Este módulo es el mecanismo (``Rule``,
``register``, los hooks, ``touch`` y ``set_origin``). Las reglas se agrupan
por interesado, un módulo cada uno, y cada módulo las declara con
``register(...)``:

- ``screens``: lo que ven las pantallas (la audiencia equivale a los permisos);
- ``isard_worker``: el trabajo de ``isard-worker`` (``worker:isard``).

Un worker nuevo que escuche es un módulo nuevo aquí, importado al final de
este fichero, y el worker declara en el suyo (``app/workers/<nombre>.py``) el
token con el que escucha, ``EVENT_TOKEN``: ``tests/test_event_rules.py``
comprueba que coinciden. El paquete importa todos sus módulos, así que cualquier proceso
que publique (la API o cualquier worker, a través de ``app.models``) tiene
todas las reglas: si las reglas de un worker estuvieran en su código
(``app/workers/…``), la API tendría que importarlo y, si no lo hiciera, el
evento no saldría, sin ningún error.

**Cómo salen.** Los emiten hooks del ORM, sin llamar a nada a mano:

- ``after_flush`` anota los objetos creados, borrados o con cambios en las
  columnas que declaran las reglas;
- ``before_commit`` hace ``flush()``, resuelve a quién va cada evento y lo
  publica con ``pg_notify`` en la misma transacción. Si hay *rollback*, no
  sale nada; un evento repetido en una transacción sale una vez, con la
  audiencia de todas sus reglas (también las de distintos interesados).

Lo publican la API y los workers por igual (cualquier ``Session``). Lo
escuchan (``app.event_listener``) la API, que lo reparte a los navegadores
(``app.event_hub`` y ``GET /events``), y los workers a los que despierta.

**Audiencia.** Cada evento lleva la lista de destinatarios, como *tokens*:
``admin`` (la administración), ``teachers:<centro>`` (el profesorado de un
centro), ``user:<id>`` (un usuario), ``users`` (cualquier usuario con sesión,
para lo que todos pueden ver, como las franjas de una maqueta) y
``worker:<nombre>`` (un worker, para el que el cambio es trabajo; sus reglas
usan ``to(...)``). Cada conexión tiene los suyos (``audience_of``) y solo
recibe los eventos que comparten alguno. Un proceso no se avisa a sí mismo:
el que declara su token con ``set_origin`` lo quita de lo que publica.

**Lo que no ven los hooks.** Las sentencias masivas (``insert()``,
``update()`` o ``delete()`` de SQLAlchemy Core, ``Query.update``) no pasan
por el ORM: tras una de ellas, si el cambio es visible, se llama a
``touch``. También para los estados que se calculan al leer (la insignia de
un gateway tras un heartbeat).

Para añadir un evento: una regla con ``register`` en el módulo de su
interesado (modelo, columnas, tipo, ids y audiencia) y su test. Ver
«Actualización en tiempo real» en ``docs/APLICACION.md``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event, inspect, text
from sqlalchemy.orm import Session, SessionTransaction

from app.models.enums import Role

logger = logging.getLogger(__name__)

#: Canal de PostgreSQL por el que viajan los eventos.
CHANNEL = "remaket_events"
#: ``pg_notify`` admite hasta 8000 bytes; se deja margen.
_MAX_PAYLOAD = 7500
#: Clave de ``Session.info`` con los eventos pendientes de la transacción.
_PENDING = "remaket_events"

# ── Audiencias ────────────────────────────────────────────────────────────────

ADMINS = "admin"
#: Cualquier usuario con sesión: solo para eventos de datos que todos pueden ver.
EVERYONE = "users"


def user(user_id: str) -> str:
    return f"user:{user_id}"


def teachers(center_id: str) -> str:
    return f"teachers:{center_id}"


def worker(name: str) -> str:
    return f"worker:{name}"


#: Token del proceso que publica (``set_origin``); ``None`` en la API.
_origin: str | None = None


def set_origin(token: str | None) -> None:
    """Declara qué worker es este proceso: sus propios cambios no le avisan.

    Si no, cada cambio que hace al trabajar le daría otra vuelta.
    """
    global _origin
    _origin = token


def audience_of(user_id: str, role: Role, center_id: str | None) -> frozenset[str]:
    """Tokens de audiencia de una conexión: los eventos que puede recibir."""
    tokens = {EVERYONE, user(user_id)}
    if role == Role.ADMIN:
        tokens.add(ADMINS)
    elif role == Role.TEACHER and center_id is not None:
        tokens.add(teachers(center_id))
    return frozenset(tokens)


# ── Reglas ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Snapshot:
    """Valores de un objeto al anotarlo: los actuales y, si cambiaron, los anteriores."""

    current: dict[str, Any]
    previous: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str) -> Any:
        return self.current.get(key)

    def values(self, key: str) -> set[Any]:
        """El valor actual y el anterior (p. ej. el centro de antes y el de ahora)."""
        return {v for v in (self.current.get(key), self.previous.get(key)) if v is not None}


Audience = Callable[[Session, list[Snapshot]], set[str]]


@dataclass(frozen=True)
class Rule:
    """Qué cambio de un modelo produce qué evento, con qué ids y para quién."""

    model: type
    event: str
    #: Columnas que el evento necesita (ids y audiencia).
    keys: tuple[str, ...]
    #: Ids que lleva el evento; ``None`` si no hay nada que avisar.
    ids: Callable[[Snapshot], dict[str, str] | None]
    audience: Audience
    #: Columnas cuyo cambio emite (``None``: todas). Altas y bajas emiten siempre.
    columns: frozenset[str] | None = None
    #: Columnas que nunca emiten (con ``columns=None``).
    ignore: frozenset[str] = frozenset()

    def watches(self, key: str) -> bool:
        if key in self.ignore:
            return False
        return self.columns is None or key in self.columns


@dataclass(frozen=True)
class Fixed:
    """Audiencia fija, sin mirar el cambio (p. ej. un worker). Se crea con ``to``."""

    tokens: frozenset[str]

    def __call__(self, _session: Session, _snaps: list[Snapshot]) -> set[str]:
        return set(self.tokens)


def to(*tokens: str) -> Fixed:
    """Audiencia fija: estos tokens (p. ej. ``to(worker("isard"))``)."""
    return Fixed(frozenset(tokens))


def one(key: str, name: str | None = None) -> Callable[[Snapshot], dict[str, str] | None]:
    """Ids del evento: una columna del objeto (``None`` si está vacía)."""

    def ids(snap: Snapshot) -> dict[str, str] | None:
        value = snap.get(key)
        return {name or key: value} if value is not None else None

    return ids


_RULES: list[Rule] = []
_BY_MODEL: dict[type, list[Rule]] = {}


def register(*rules: Rule) -> None:
    """Declara reglas: cada módulo del paquete, las de su interesado."""
    for rule in rules:
        _RULES.append(rule)
        _BY_MODEL.setdefault(rule.model, []).append(rule)


def rules() -> tuple[Rule, ...]:
    """Todas las reglas declaradas, de todos los interesados."""
    return tuple(_RULES)


# ── Anotación (after_flush y touch) ───────────────────────────────────────────

#: Eventos pendientes: (tipo, ids) → [(regla, snapshot)]. La misma clave sale una vez.
Pending = dict[tuple[str, tuple[tuple[str, str], ...]], list[tuple[Rule, Snapshot]]]


def _pending(session: Session) -> Pending:
    return session.info.setdefault(_PENDING, {})


def _add(session: Session, rule: Rule, snap: Snapshot) -> None:
    ids = rule.ids(snap)
    if ids is None:
        return
    key = (rule.event, tuple(sorted(ids.items())))
    _pending(session).setdefault(key, []).append((rule, snap))


def _snapshot(session: Session, obj: Any, keys: Iterable[str], deleted: bool) -> Snapshot:
    state = inspect(obj)
    current: dict[str, Any] = {}
    previous: dict[str, Any] = {}
    for key in keys:
        if key in state.dict:
            current[key] = state.dict[key]
        elif not deleted:
            current[key] = getattr(obj, key)  # columna caducada tras un commit: se carga
        history = state.attrs[key].history
        if history.deleted and history.deleted[0] is not None:
            previous[key] = history.deleted[0]
    return Snapshot(current, previous)


def _changed(obj: Any, rule: Rule) -> bool:
    state = inspect(obj)
    return any(
        rule.watches(attr.key) and state.attrs[attr.key].history.has_changes()
        for attr in state.mapper.column_attrs
    )


def _after_flush(session: Session, _flush_context: Any) -> None:
    for objects, kind in ((session.new, "new"), (session.dirty, "dirty"), (session.deleted, "deleted")):
        for obj in objects:
            for rule in _BY_MODEL.get(type(obj), ()):
                if kind == "dirty" and not _changed(obj, rule):
                    continue
                _add(session, rule, _snapshot(session, obj, rule.keys, kind == "deleted"))


def touch(session: Session, target: Any, event_type: str, **values: Any) -> None:
    """Anota a mano un evento que los hooks no ven.

    ``target`` es un objeto (se usan sus valores) o un modelo; con un modelo,
    ``values`` da las columnas que la regla necesita (``keys``). Sale en el
    siguiente ``commit()``, como los demás.
    """
    model = target if isinstance(target, type) else type(target)
    rules = [r for r in _BY_MODEL.get(model, ()) if r.event == event_type]
    if not rules:
        raise ValueError(f"{model.__name__} no tiene el evento {event_type}")
    for rule in rules:
        if isinstance(target, type):
            snap = Snapshot({k: values.get(k) for k in rule.keys})
        else:
            snap = _snapshot(session, target, rule.keys, deleted=False)
        _add(session, rule, snap)


# ── Publicación (before_commit) ───────────────────────────────────────────────


def _payloads(event: dict[str, str], audience: list[str]) -> Iterator[str]:
    """Mensajes de ``pg_notify``: si la audiencia no cabe en uno, en varios."""
    chunk: list[str] = []
    for token in audience:
        candidate = json.dumps({"event": event, "audience": [*chunk, token]})
        if chunk and len(candidate.encode()) > _MAX_PAYLOAD:
            yield json.dumps({"event": event, "audience": chunk})
            chunk = []
        chunk.append(token)
    if chunk:
        yield json.dumps({"event": event, "audience": chunk})


def _before_commit(session: Session) -> None:
    session.flush()
    pending: Pending = session.info.pop(_PENDING, None) or {}
    for (event_type, ids), changes in pending.items():
        by_rule: dict[Rule, list[Snapshot]] = {}
        for rule, snap in changes:
            by_rule.setdefault(rule, []).append(snap)
        audience: set[str] = set()
        for rule, snaps in by_rule.items():
            audience |= rule.audience(session, snaps)
        audience.discard(_origin)
        if not audience:
            continue
        _publish(session, {"type": event_type, **dict(ids)}, audience)


def _publish(session: Session, message: dict[str, str], audience: set[str]) -> None:
    for payload in _payloads(message, sorted(audience)):
        session.execute(text("SELECT pg_notify(:channel, :payload)"), {"channel": CHANNEL, "payload": payload})


def _after_transaction_end(session: Session, transaction: SessionTransaction) -> None:
    # Tras un rollback (o un commit, que ya los ha publicado) no queda nada pendiente.
    if transaction.parent is None:
        session.info.pop(_PENDING, None)


def _install() -> None:
    if not event.contains(Session, "after_flush", _after_flush):
        event.listen(Session, "after_flush", _after_flush)
        event.listen(Session, "before_commit", _before_commit)
        event.listen(Session, "after_transaction_end", _after_transaction_end)


_install()

# Las reglas de cada interesado: al final, porque usan lo de arriba. Un módulo
# que no se importe aquí no carga sus reglas en ningún proceso.
from app.events import isard_worker, screens  # noqa: E402,F401
from app.events.isard_worker import ISARD_WORKER  # noqa: E402,F401
