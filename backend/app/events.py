"""Bus de eventos en tiempo real: qué cambios se avisan y a quién.

Un evento solo avisa: lleva un tipo y unos ids (``{"type": "gateway.changed",
"gateway_id": "…"}``), nunca datos. La pantalla que lo recibe vuelve a pedir
los suyos a su endpoint REST, así que los permisos siguen en un único sitio.

**Cómo salen.** Los emiten hooks del ORM, sin llamar a nada a mano:

- ``after_flush`` anota los objetos creados, borrados o con cambios en las
  columnas que declara ``RULES``;
- ``before_commit`` hace ``flush()``, resuelve a quién va cada evento y lo
  publica con ``pg_notify`` en la misma transacción. Si hay *rollback*, no
  sale nada; un evento repetido en una transacción sale una vez.

Lo publican la API y los workers por igual (cualquier ``Session``). Lo
escuchan (``app.event_listener``) la API, que lo reparte a los navegadores
(``app.event_hub`` y ``GET /events``), y los workers a los que despierta.

**Audiencia.** Cada evento lleva la lista de destinatarios, como *tokens*:
``admin`` (la administración), ``teachers:<centro>`` (el profesorado de un
centro), ``user:<id>`` (un usuario), ``users`` (cualquier usuario con sesión,
para lo que todos pueden ver, como las franjas de una maqueta) y
``worker:<nombre>`` (un worker, para el que el cambio es trabajo). Cada
conexión tiene los suyos (``audience_of``) y solo recibe los eventos que
comparten alguno. Un proceso no se avisa a sí mismo: el que declara su token
con ``set_origin`` lo quita de lo que publica.

**Lo que no ven los hooks.** Las sentencias masivas (``insert()``,
``update()`` o ``delete()`` de SQLAlchemy Core, ``Query.update``) no pasan
por el ORM: tras una de ellas, si el cambio es visible, se llama a
``touch``. También para los estados que se calculan al leer (la insignia de
un gateway tras un heartbeat).

Para añadir un evento: una entrada en ``RULES`` (modelo, columnas, tipo, ids
y audiencia) y su test. Ver «Actualización en tiempo real» en
``docs/APLICACION.md``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event, inspect, select, text
from sqlalchemy.orm import Session, SessionTransaction

from app.models import (
    AvailabilitySlot,
    Gateway,
    GatewayBackup,
    IsardCatalogTemplate,
    LinkedAccount,
    Mockup,
    MockupDevice,
    MockupImage,
    MockupResource,
    MockupTranslation,
    PasswordOutbox,
    Reservation,
    User,
    VmDeployment,
)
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


#: ``isard-worker``: contraseñas en cola, reservas, maquetas y gateways por sincronizar.
ISARD_WORKER = worker("isard")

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


# ── Tabla de eventos ──────────────────────────────────────────────────────────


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


def _users(snaps: list[Snapshot], key: str) -> set[str]:
    return {user(uid) for s in snaps for uid in s.values(key)}


def _center_teachers(session: Session, mockup_ids: Iterable[str]) -> set[str]:
    ids = set(mockup_ids)
    if not ids:
        return set()
    centers = session.scalars(select(Mockup.training_center_id).where(Mockup.id.in_(ids)))
    return {teachers(c) for c in centers if c}


def _reservation_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El alumno de la reserva y el profesorado del centro de la maqueta."""
    return _users(snaps, "student_id") | _center_teachers(
        session, {m for s in snaps for m in s.values("mockup_id")}
    )


def _deployment_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    ids = {r for s in snaps for r in s.values("reservation_id")}
    if not ids:
        return set()
    rows = session.execute(
        select(Reservation.student_id, Reservation.mockup_id).where(Reservation.id.in_(ids))
    ).all()
    return {user(r.student_id) for r in rows} | _center_teachers(session, {r.mockup_id for r in rows})


def _linked_account_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El usuario (su perfil) y la administración (la lista de usuarios)."""
    return {ADMINS} | _users(snaps, "user_id")


def _gateway_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y el profesorado del centro (el de antes y el de ahora)."""
    return {ADMINS} | {teachers(c) for s in snaps for c in s.values("training_center_id")}


def _mockup_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y el profesorado del centro de la maqueta."""
    return {ADMINS} | {teachers(c) for s in snaps for c in s.values("training_center_id")}


def _mockup_parts_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """Lo mismo para las partes de la ficha (textos, imágenes, recursos)."""
    return {ADMINS} | _center_teachers(session, {m for s in snaps for m in s.values("mockup_id")})


def _everyone(session: Session, snaps: list[Snapshot]) -> set[str]:
    return {EVERYONE}


def _user_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y, si es alumnado, el profesorado de su centro (el de antes y el de ahora)."""
    centers = {c for s in snaps if Role.STUDENT in s.values("role") for c in s.values("training_center_id")}
    return {ADMINS} | {teachers(c) for c in centers}


def _templates_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El profesorado del centro del propietario de cada plantilla (su profesor vinculado)."""
    owners = {o for s in snaps for o in s.values("owner_id")}
    if not owners:
        return set()
    centers = session.scalars(
        select(User.training_center_id)
        .join(LinkedAccount, LinkedAccount.user_id == User.id)
        .where(LinkedAccount.external_id.in_(owners), User.role == Role.TEACHER)
    )
    return {teachers(c) for c in centers if c}


def _linked_teacher_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El profesorado del centro del profesor que vincula (o desvincula) su cuenta."""
    ids = {u for s in snaps for u in s.values("user_id")}
    if not ids:
        return set()
    centers = session.scalars(
        select(User.training_center_id).where(User.id.in_(ids), User.role == Role.TEACHER)
    )
    return {teachers(c) for c in centers if c}


def _backup_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    ids = {g for s in snaps for g in s.values("gateway_id")}
    centers = session.scalars(select(Gateway.training_center_id).where(Gateway.id.in_(ids))) if ids else []
    return {ADMINS} | {teachers(c) for c in centers if c}


def _devices_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración, el profesorado del centro y el alumnado con una reserva en
    curso de la maqueta.

    La administración, por la lista de gateways: cuenta los equipos de cada maqueta,
    y añadir o quitar uno no cambia el gateway.
    """
    from app.services.gateway_service import ongoing_reservations

    mockup_ids = {m for s in snaps for m in s.values("mockup_id")}
    if not mockup_ids:
        return set()
    students = session.scalars(
        ongoing_reservations(mockup_ids).with_only_columns(Reservation.student_id).distinct()
    )
    return {ADMINS} | {user(s) for s in students} | _center_teachers(session, mockup_ids)


def _to(*tokens: str) -> Audience:
    """Audiencia fija (p. ej. un worker)."""
    return lambda _session, _snaps: set(tokens)


def _one(key: str, name: str | None = None) -> Callable[[Snapshot], dict[str, str] | None]:
    """Ids del evento: una columna del objeto (``None`` si está vacía)."""

    def ids(snap: Snapshot) -> dict[str, str] | None:
        value = snap.get(key)
        return {name or key: value} if value is not None else None

    return ids


#: Telemetría del heartbeat de los gateways: cambia en cada uno y no emite. Si el
#: heartbeat cambia la insignia visible, lo avisa ``gateway_service.record_heartbeat``.
GATEWAY_TELEMETRY = frozenset(
    {
        "last_seen_at",
        "uptime_seconds",
        "cpu_load",
        "free_memory",
        "tunnel_handshake_at",
        "heartbeat_interval_sent",
        "heartbeat_expected_gap",
        "config_error_at",  # se renueva en cada heartbeat mientras dura el error
        "backup_requested_at",
        "updated_at",
    }
)

RULES: tuple[Rule, ...] = (
    Rule(
        Reservation,
        "reservation.changed",
        keys=("id", "student_id", "mockup_id"),
        ids=_one("id", "reservation_id"),
        audience=_reservation_audience,
        columns=frozenset({"status", "slot_id", "mockup_id", "student_id"}),
    ),
    Rule(
        VmDeployment,
        "reservation.changed",
        keys=("reservation_id",),
        ids=_one("reservation_id"),
        audience=_deployment_audience,
        # ``access_url`` solo importa presente o ausente; el evento no la lleva.
        columns=frozenset({"status", "access_url", "last_error", "reservation_id"}),
    ),
    Rule(
        LinkedAccount,
        "linked_account.changed",
        keys=("user_id", "provider"),
        ids=_one("provider"),
        audience=_linked_account_audience,
        ignore=frozenset({"updated_at"}),
    ),
    Rule(
        PasswordOutbox,
        "linked_account.changed",
        keys=("user_id", "provider"),
        ids=_one("provider"),
        audience=_linked_account_audience,
        columns=frozenset({"sealed", "last_error"}),
    ),
    Rule(
        Gateway,
        "gateway.changed",
        keys=("id", "training_center_id"),
        ids=_one("id", "gateway_id"),
        audience=_gateway_audience,
        ignore=GATEWAY_TELEMETRY,
    ),
    Rule(
        GatewayBackup,
        "gateway.changed",
        keys=("gateway_id",),
        ids=_one("gateway_id"),
        audience=_backup_audience,
        columns=frozenset({"reviewed_at", "manual_change"}),
    ),
    Rule(
        Mockup,
        "mockup.changed",
        keys=("id", "training_center_id"),
        ids=_one("id", "mockup_id"),
        audience=_mockup_audience,
        ignore=frozenset({"updated_at"}),
    ),
    # Guardar la ficha sustituye sus textos, imágenes y recursos.
    *(
        Rule(part, "mockup.changed", keys=("mockup_id",), ids=_one("mockup_id"), audience=_mockup_parts_audience)
        for part in (MockupTranslation, MockupImage, MockupResource)
    ),
    # Las franjas y su ocupación: el calendario de la maqueta lo ve todo el que
    # tiene sesión, y el evento solo lleva el id de la maqueta (público).
    Rule(
        AvailabilitySlot,
        "slots.changed",
        keys=("mockup_id",),
        ids=_one("mockup_id"),
        audience=_everyone,
    ),
    Rule(
        Reservation,
        "slots.changed",
        keys=("mockup_id",),
        ids=_one("mockup_id"),
        audience=_everyone,
        columns=frozenset({"status", "slot_id", "mockup_id"}),
    ),
    Rule(
        User,
        "user.changed",
        keys=("id", "role", "training_center_id"),
        ids=_one("id", "user_id"),
        audience=_user_audience,
        columns=frozenset(
            {"first_name", "last_name", "email", "role", "locale", "is_active", "must_change_password", "training_center_id"}
        ),
    ),
    # El catálogo lo sincroniza isard-worker de una vez: un solo aviso, sin ids.
    Rule(
        IsardCatalogTemplate,
        "isard_templates.changed",
        keys=("owner_id",),
        ids=lambda _snap: {},
        audience=_templates_audience,
        ignore=frozenset({"synced_at"}),
    ),
    # Las plantillas de un profesor se ofrecen a su centro en cuanto su cuenta
    # de IsardVDI queda vinculada.
    Rule(
        LinkedAccount,
        "isard_templates.changed",
        keys=("user_id", "external_id"),
        # Solo si tiene (o tenía) usuario en IsardVDI.
        ids=lambda snap: {} if snap.values("external_id") else None,
        audience=_linked_teacher_audience,
        columns=frozenset({"external_id"}),
    ),
    Rule(
        MockupDevice,
        "mockup.devices_changed",
        keys=("mockup_id",),
        ids=_one("mockup_id"),
        audience=_devices_audience,
        columns=frozenset({"name", "ip", "position", "reachable", "mockup_id"}),
    ),
    # ── Trabajo para isard-worker ─────────────────────────────────────────
    # Mismo tipo e ids que las reglas de las pantallas: en una transacción sale
    # un solo mensaje, con la audiencia de todas.
    # Contraseña nueva en cola (la API la sustituye en la misma fila).
    Rule(
        PasswordOutbox,
        "linked_account.changed",
        keys=("provider",),
        ids=_one("provider"),
        audience=_to(ISARD_WORKER),
        columns=frozenset({"sealed"}),
    ),
    # Reserva nueva, anulada o cambiada de franja: su máquina.
    Rule(
        Reservation,
        "reservation.changed",
        keys=("id",),
        ids=_one("id", "reservation_id"),
        audience=_to(ISARD_WORKER),
        columns=frozenset({"status", "slot_id"}),
    ),
    # Maqueta con plantilla: su usuario de IsardVDI.
    Rule(
        Mockup,
        "mockup.changed",
        keys=("id",),
        ids=_one("id", "mockup_id"),
        audience=_to(ISARD_WORKER),
        columns=frozenset({"isard_template_id"}),
    ),
    # Gateway nuevo o reasignado: su grupo y su miembro.
    Rule(
        Gateway,
        "gateway.changed",
        keys=("id",),
        ids=_one("id", "gateway_id"),
        audience=_to(ISARD_WORKER),
        columns=frozenset({"mockup_id", "isard_group_id", "isard_member_id"}),
    ),
    # Sin conexión, el estado de los equipos se vuelve desconocido; al asignar
    # o quitar el gateway, cambia de dónde sale.
    Rule(
        Gateway,
        "mockup.devices_changed",
        keys=("mockup_id",),
        ids=_one("mockup_id"),
        audience=_devices_audience,
        columns=frozenset({"alert_offline_since", "mockup_id"}),
    ),
)

_BY_MODEL: dict[type, list[Rule]] = {}
for _rule in RULES:
    _BY_MODEL.setdefault(_rule.model, []).append(_rule)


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
