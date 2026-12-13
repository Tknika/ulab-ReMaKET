"""Eventos en tiempo real: hooks del ORM (app/events.py), reparto (app/event_hub.py)
y ``GET /events``.

Los tests que necesitan que la notificación llegue de verdad confirman con
``race_engine`` (la transacción de ``db_session`` nunca se confirma, así que su
``pg_notify`` no sale). El resto espía lo que se publica en cada ``commit()``.
"""

import asyncio
import json
from collections.abc import Callable, Generator
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session

from app import events
from app.auth.jwt import create_access_token
from app.config import settings
from app.dependencies import get_db
from app.event_hub import MAX_STREAMS_PER_USER, QUEUE_SIZE, RESYNC, EventHub, Subscriber
from app.main import app
from app.models import Gateway, LinkedAccount, MockupDevice
from app.models.enums import LinkedAccountStatus, Role
from app.routers import events as events_router
from tests.test_api_gateways import HEARTBEAT, _assign, _beat, _create, _enroll, _mockup_payload
from tests.test_api_gateways import world as _gateways_world


@pytest.fixture()
def world(make_center, make_user, make_slot) -> dict:
    """El mismo escenario que los tests de gateways."""
    return _gateways_world.__wrapped__(make_center, make_user, make_slot)


# ── Utilidades ────────────────────────────────────────────────────────────────


def _conninfo(engine: Engine) -> str:
    return make_url(engine.url).set(drivername="postgresql").render_as_string(hide_password=False)


@pytest.fixture()
def received(db_engine: Engine) -> Generator[Callable[[], list[dict]], None, None]:
    """Escucha el canal de verdad; devuelve los mensajes que han llegado."""
    conn = psycopg.connect(_conninfo(db_engine), autocommit=True)
    conn.execute(f"LISTEN {events.CHANNEL}")

    def _received(timeout: float = 0.5) -> list[dict]:
        return [json.loads(n.payload) for n in conn.notifies(timeout=timeout)]

    yield _received
    conn.close()


@pytest.fixture()
def published(monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict, set[str]]]:
    """Lo que se publica en cada ``commit()`` (evento y audiencia)."""
    sent: list[tuple[dict, set[str]]] = []
    monkeypatch.setattr(events, "_publish", lambda _s, message, audience: sent.append((message, audience)))
    return sent


def _of_type(sent: list[tuple[dict, set[str]]], event_type: str) -> list[tuple[dict, set[str]]]:
    return [(m, a) for m, a in sent if m["type"] == event_type]


# ── Hooks del ORM: transacción ────────────────────────────────────────────────


def test_commit_emits_and_rollback_does_not(race_engine: Engine, race_teacher: str, received) -> None:
    with Session(race_engine) as db:
        db.add(LinkedAccount(user_id=race_teacher, provider="isard"))
        db.flush()
        db.rollback()
    assert received() == []

    with Session(race_engine) as db:
        db.add(LinkedAccount(user_id=race_teacher, provider="isard"))
        db.commit()
    assert received() == [
        {
            "event": {"type": "linked_account.changed", "provider": "isard"},
            "audience": ["admin", f"user:{race_teacher}"],
        }
    ]


def test_repeated_events_in_a_transaction_go_out_once(
    race_engine: Engine, race_teacher: str, received
) -> None:
    with Session(race_engine) as db:
        account = LinkedAccount(user_id=race_teacher, provider="isard")
        db.add(account)
        db.commit()
        received()

        account.status = LinkedAccountStatus.LINKED
        db.flush()
        account.last_error = "uno"
        db.flush()
        account.last_error = "dos"
        events.touch(db, account, "linked_account.changed")
        db.commit()
    assert len(received()) == 1


def test_unchanged_values_do_not_emit(race_engine: Engine, race_teacher: str, received) -> None:
    with Session(race_engine) as db:
        account = LinkedAccount(user_id=race_teacher, provider="isard", last_error="x")
        db.add(account)
        db.commit()
        received()
        db.refresh(account)  # como en los servicios: el objeto se lee en la transacción
        account.last_error = "x"
        db.commit()
    assert received() == []


def test_large_audiences_are_split_to_fit_pg_notify() -> None:
    audience = [f"user:{i:040d}" for i in range(500)]
    payloads = list(events._payloads({"type": "x"}, audience))
    assert len(payloads) > 1
    assert all(len(p.encode()) <= events._MAX_PAYLOAD for p in payloads)
    assert [t for p in payloads for t in json.loads(p)["audience"]] == audience


# ── Catálogo y audiencias ─────────────────────────────────────────────────────


def test_a_new_reservation_goes_to_the_student_and_the_center_teachers(
    client, auth_headers, make_center, make_user, make_slot, published
) -> None:
    center, other = make_center(), make_center(name="Otro", code="OTRO")
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    student = make_user(email="s@x.local", training_center_id=center.id)
    make_user(email="o@x.local", role=Role.TEACHER, training_center_id=other.id)
    _, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)
    published.clear()

    response = client.post("/reservations", json={"slot_id": slot.id}, headers=auth_headers(student))
    assert response.status_code == 201, response.text
    assert _of_type(published, "reservation.changed") == [
        (
            {"type": "reservation.changed", "reservation_id": response.json()["id"]},
            {f"user:{student.id}", f"teachers:{center.id}", events.ISARD_WORKER},
        )
    ]


def test_cancelling_and_booking_again_emits_for_each_reservation(
    client, auth_headers, make_center, make_user, make_slot, published
) -> None:
    """La reserva nueva es otra fila: sus eventos llevan su id, no el de la anulada."""
    center = make_center()
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    student = make_user(email="s@x.local", training_center_id=center.id)
    mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)
    audience = {f"user:{student.id}", f"teachers:{center.id}", events.ISARD_WORKER}
    slots_changed = ({"type": "slots.changed", "mockup_id": mockup.id}, {"users"})
    first = client.post("/reservations", json={"slot_id": slot.id}, headers=auth_headers(student)).json()

    published.clear()
    cancelled = client.delete(f"/reservations/{first['id']}", headers=auth_headers(student))
    assert cancelled.status_code == 204, cancelled.text
    assert _of_type(published, "reservation.changed") == [
        ({"type": "reservation.changed", "reservation_id": first["id"]}, audience)
    ]
    assert slots_changed in published

    published.clear()
    again = client.post("/reservations", json={"slot_id": slot.id}, headers=auth_headers(student))
    assert again.status_code == 201, again.text
    assert _of_type(published, "reservation.changed") == [
        ({"type": "reservation.changed", "reservation_id": again.json()["id"]}, audience)
    ]
    assert slots_changed in published


def test_gateway_events_skip_teachers_of_other_centers(client, world, auth_headers, published) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin, training_center_id=world["center"].id)
    gateway_id = created["gateway"]["id"]
    [(message, audience)] = _of_type(published, "gateway.changed")
    assert message == {"type": "gateway.changed", "gateway_id": gateway_id}
    # Gateway nuevo: también para isard-worker, que tiene que crear su grupo.
    assert audience == {"admin", f"teachers:{world['center'].id}", events.ISARD_WORKER}

    # Al reparto llega a la administración y al profesorado del centro, a nadie más.
    hub = EventHub()
    subscribers = {
        name: Subscriber(user.id, events.audience_of(user.id, user.role, user.training_center_id))
        for name, user in (
            ("admin", world["admin"]),
            ("teacher", world["teacher"]),
            ("outsider", world["outsider"]),
        )
    }
    hub._subscribers.update(subscribers.values())
    hub.dispatch(json.dumps({"event": message, "audience": sorted(audience)}))
    assert {name: s.queue.qsize() for name, s in subscribers.items()} == {
        "admin": 1,
        "teacher": 1,
        "outsider": 0,
    }


def test_moving_a_gateway_tells_both_centers(client, world, auth_headers, published) -> None:
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    published.clear()
    response = client.patch(
        f"/gateways/{gateway_id}", json={"name": "hex-01", "training_center_id": world["other"].id}, headers=admin
    )
    assert response.status_code == 200, response.text
    [(_, audience)] = _of_type(published, "gateway.changed")
    assert audience == {"admin", f"teachers:{world['center'].id}", f"teachers:{world['other'].id}"}


def test_mockup_changes_tell_admins_and_its_center(world, db_session: Session, published) -> None:
    mockup, center = world["mockup"], world["center"]

    # La plantilla de IsardVDI (lo que necesita el worker para crear su usuario).
    mockup.isard_template_id = "tpl-1"
    db_session.commit()
    assert published == [
        ({"type": "mockup.changed", "mockup_id": mockup.id}, {"admin", f"teachers:{center.id}", events.ISARD_WORKER})
    ]

    # Otro cambio, que no es trabajo para isard-worker: solo las pantallas.
    published.clear()
    mockup.name = "Maqueta renombrada"
    db_session.commit()
    assert published == [({"type": "mockup.changed", "mockup_id": mockup.id}, {"admin", f"teachers:{center.id}"})]

    # Solo ``updated_at``: nada.
    published.clear()
    mockup.updated_at = datetime.now(UTC)
    db_session.commit()
    assert published == []


def test_heartbeat_telemetry_does_not_emit(client, world, auth_headers, published) -> None:
    admin = auth_headers(world["admin"])
    secret = _enroll(client, _create(client, admin, training_center_id=world["center"].id)["command"])
    assert _beat(client, secret).status_code == 200
    assert _of_type(published, "gateway.changed")  # pasa a estar en línea
    published.clear()

    # Mismo estado con otra telemetría: nada.
    assert _beat(client, secret).status_code == 200
    assert _beat(client, secret, {**HEARTBEAT, "uptime": 7200, "cpu-load": 50, "free-memory": 1}).status_code == 200
    assert published == []

    # El túnel se cae (handshake antiguo): cambia la insignia.
    down = {**HEARTBEAT, "wireguard": [{"interface": "wg-isard", "last-handshake": 600}]}
    assert _beat(client, secret, down).status_code == 200
    assert [m["type"] for m, _ in published] == ["gateway.changed"]


def test_heartbeat_emits_when_a_device_changes_reachability(
    client, world, auth_headers, db_session: Session, published
) -> None:
    admin, teacher = auth_headers(world["admin"]), auth_headers(world["teacher"])
    created = _create(client, admin, training_center_id=world["center"].id)
    secret = _enroll(client, created["command"])
    mockup = world["mockup"]
    assert _assign(client, teacher, created["gateway"]["id"], mockup.id).status_code == 200
    db_session.add(MockupDevice(mockup_id=mockup.id, name="PLC", ip="192.168.88.10"))
    db_session.commit()
    up = {**HEARTBEAT, "devices": [{"ip": "192.168.88.10", "up": True}]}
    assert _beat(client, secret, up).status_code == 200
    published.clear()

    assert _beat(client, secret, up).status_code == 200
    assert published == []

    down = {**HEARTBEAT, "devices": [{"ip": "192.168.88.10", "up": False}]}
    assert _beat(client, secret, down).status_code == 200
    types = sorted(m["type"] for m, _ in published)
    assert types == ["gateway.changed", "mockup.devices_changed"]
    [(message, audience)] = _of_type(published, "mockup.devices_changed")
    assert message == {"type": "mockup.devices_changed", "mockup_id": mockup.id}
    assert audience == {"admin", f"teachers:{world['center'].id}"}  # sin reservas en curso


def test_device_events_reach_students_with_an_ongoing_reservation(
    db_session: Session, make_center, make_user, make_slot, published
) -> None:
    from app.models import Reservation

    center = make_center()
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    now_student = make_user(email="ahora@x.local", training_center_id=center.id)
    later_student = make_user(email="luego@x.local", training_center_id=center.id)
    now = datetime.now(UTC)
    mockup, ongoing = make_slot(
        training_center_id=center.id, created_by_id=teacher.id, starts_at=now, ends_at=now + timedelta(hours=1)
    )
    _, later = make_slot(training_center_id=center.id, created_by_id=teacher.id)
    later.mockup_id = mockup.id
    db_session.add_all(
        [
            Reservation(mockup_id=mockup.id, slot_id=ongoing.id, student_id=now_student.id),
            Reservation(mockup_id=mockup.id, slot_id=later.id, student_id=later_student.id),
            MockupDevice(mockup_id=mockup.id, name="PLC", ip="192.168.88.10"),
        ]
    )
    db_session.commit()
    published.clear()

    device = db_session.query(MockupDevice).filter_by(mockup_id=mockup.id).one()
    device.reachable = True
    db_session.commit()
    assert published == [
        (
            {"type": "mockup.devices_changed", "mockup_id": mockup.id},
            {"admin", f"teachers:{center.id}", f"user:{now_student.id}"},
        )
    ]


def test_every_session_hears_public_events() -> None:
    assert events.EVERYONE in events.audience_of("u1", Role.STUDENT, "c1")
    assert events.EVERYONE in events.audience_of("u2", Role.ADMIN, None)


def test_mockup_texts_and_removal_tell_admins_and_its_center(client, world, auth_headers, published) -> None:
    teacher = auth_headers(world["teacher"])
    mockup_id = world["mockup"].id
    published.clear()

    # Solo cambian los textos (tablas aparte): también avisa.
    response = client.patch(f"/mockups/manage/{mockup_id}", json=_mockup_payload("PLC Siemens", None), headers=teacher)
    assert response.status_code == 200, response.text
    assert _of_type(published, "mockup.changed") == [
        ({"type": "mockup.changed", "mockup_id": mockup_id}, {"admin", f"teachers:{world['center'].id}"})
    ]

    published.clear()
    assert client.delete(f"/mockups/manage/{world['robot'].id}", headers=teacher).status_code == 204
    [(message, audience)] = _of_type(published, "mockup.changed")
    assert message == {"type": "mockup.changed", "mockup_id": world["robot"].id}
    # La baja también es trabajo para isard-worker (el usuario de la maqueta).
    assert audience == {"admin", f"teachers:{world['center'].id}", events.ISARD_WORKER}


def test_slots_and_their_occupancy_go_to_everyone(client, world, auth_headers, make_user, published) -> None:
    teacher = auth_headers(world["teacher"])
    mockup_id = world["mockup"].id
    published.clear()
    starts = datetime.now(UTC) + timedelta(days=2)
    created = client.post(
        f"/mockups/manage/{mockup_id}/slots",
        json={"starts_at": starts.isoformat(), "ends_at": (starts + timedelta(hours=1)).isoformat(), "capacity": 2},
        headers=teacher,
    )
    assert created.status_code == 201, created.text
    assert published == [({"type": "slots.changed", "mockup_id": mockup_id}, {"users"})]

    # Una reserva cambia la ocupación: avisa a todos (solo el id de la maqueta) y,
    # aparte, a quien puede ver la reserva.
    student = make_user(email="s@x.local", training_center_id=world["center"].id)
    published.clear()
    reserved = client.post("/reservations", json={"slot_id": created.json()["id"]}, headers=auth_headers(student))
    assert reserved.status_code == 201, reserved.text
    assert sorted(m["type"] for m, _ in published) == ["reservation.changed", "slots.changed"]
    assert _of_type(published, "slots.changed") == [({"type": "slots.changed", "mockup_id": mockup_id}, {"users"})]

    published.clear()
    cancelled = client.patch(
        f"/mockups/manage/{mockup_id}/slots/{created.json()['id']}/cancel", json={"reason": "Avería"}, headers=teacher
    )
    assert cancelled.status_code == 200, cancelled.text
    assert ({"type": "slots.changed", "mockup_id": mockup_id}, {"users"}) in published


def _user_body(user, **changes) -> dict:
    return {
        "first_name": user.first_name, "last_name": user.last_name, "email": user.email,
        "role": user.role.value, "locale": user.locale.value, "is_active": user.is_active,
        "training_center_id": user.training_center_id, **changes,
    }


def test_user_changes_go_to_admins_and_the_students_teachers(client, world, auth_headers, make_user, published) -> None:
    student = make_user(email="s@x.local", training_center_id=world["center"].id)
    published.clear()
    response = client.patch(
        f"/users/students/{student.id}",
        json=_user_body(student, first_name="Ane"),
        headers=auth_headers(world["teacher"]),
    )
    assert response.status_code == 200, response.text
    assert _of_type(published, "user.changed") == [
        ({"type": "user.changed", "user_id": student.id}, {"admin", f"teachers:{world['center'].id}"})
    ]

    # Un profesor: solo la administración (el profesorado no ve la lista de profesores).
    published.clear()
    response = client.patch(
        f"/users/manage/{world['colleague'].id}",
        json=_user_body(world["colleague"], first_name="Jon"),
        headers=auth_headers(world["admin"]),
    )
    assert response.status_code == 200, response.text
    assert _of_type(published, "user.changed") == [
        ({"type": "user.changed", "user_id": world["colleague"].id}, {"admin"})
    ]


def test_the_template_catalog_tells_the_owners_center(db_session: Session, world, published) -> None:
    from app.integrations.isard.client import IsardTemplate
    from app.services import isard_catalog

    db_session.add(
        LinkedAccount(
            user_id=world["teacher"].id, provider="isard", external_id="isard-t",
            username="t@x.local", status=LinkedAccountStatus.LINKED,
        )
    )
    db_session.commit()
    assert _of_type(published, "isard_templates.changed") == [
        ({"type": "isard_templates.changed"}, {f"teachers:{world['center'].id}"})
    ]

    published.clear()
    now = datetime.now(UTC)
    catalog = [IsardTemplate("t1", "PLC", None, "isard-t", "Stopped"), IsardTemplate("t2", "CNC", None, "nadie", None)]
    isard_catalog.sync(db_session, catalog, now=now)
    # Una sola vez por sincronización, al centro del propietario.
    assert published == [({"type": "isard_templates.changed"}, {f"teachers:{world['center'].id}"})]

    # Sin cambios (solo synced_at): nada.
    published.clear()
    isard_catalog.sync(db_session, catalog, now=now + timedelta(minutes=1))
    assert published == []


def test_monitor_marking_a_gateway_offline_emits(client, world, auth_headers, db_session: Session, published) -> None:
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    published.clear()
    gateway = db_session.get(Gateway, gateway_id)
    gateway.alert_offline_since = datetime.now(UTC)
    db_session.commit()
    assert [m["type"] for m, _ in published] == ["gateway.changed"]


def test_queued_password_marks_the_account_as_syncing(db_session: Session, make_user, published) -> None:
    from app.models import PasswordOutbox

    admin = make_user(email="a@x.local", role=Role.ADMIN)
    published.clear()
    events.touch(db_session, PasswordOutbox, "linked_account.changed", user_id=admin.id, provider="isard")
    db_session.commit()
    assert published == [
        ({"type": "linked_account.changed", "provider": "isard"}, {"admin", f"user:{admin.id}", events.ISARD_WORKER})
    ]


def test_a_process_does_not_tell_itself(db_session: Session, make_user, published) -> None:
    """``set_origin``: isard-worker no se avisa de sus propios cambios."""
    from app.models import PasswordOutbox

    admin = make_user(email="a@x.local", role=Role.ADMIN)
    published.clear()
    events.set_origin(events.ISARD_WORKER)
    try:
        events.touch(db_session, PasswordOutbox, "linked_account.changed", user_id=admin.id, provider="isard")
        db_session.commit()
    finally:
        events.set_origin(None)
    assert published == [({"type": "linked_account.changed", "provider": "isard"}, {"admin", f"user:{admin.id}"})]


def test_touch_rejects_unknown_events(db_session: Session) -> None:
    with pytest.raises(ValueError):
        events.touch(db_session, LinkedAccount, "gateway.changed", user_id="x")


# ── Reparto ───────────────────────────────────────────────────────────────────


def test_slow_clients_get_resync_instead_of_blocking() -> None:
    subscriber = Subscriber("u", frozenset({"user:u"}))
    for i in range(QUEUE_SIZE + 5):
        subscriber.put({"type": "x", "n": str(i)})
    # Lo pendiente se tira: con ``resync`` lo vuelve a pedir todo.
    assert subscriber.queue.qsize() == 1
    assert asyncio.run(subscriber.get()) == RESYNC
    subscriber.put({"type": "x"})
    assert subscriber.queue.qsize() == 1


def test_reconnecting_to_postgres_resyncs_everyone() -> None:
    hub = EventHub()
    subscriber = Subscriber("u", frozenset({"user:u"}), live=True)
    hub._subscribers.add(subscriber)
    hub._disconnected()
    hub._connected()
    assert asyncio.run(subscriber.get()) == RESYNC
    hub._connected()  # sin corte de por medio, nada
    assert subscriber.queue.empty()


def test_malformed_messages_are_ignored() -> None:
    hub = EventHub()
    subscriber = Subscriber("u", frozenset({"user:u"}))
    hub._subscribers.add(subscriber)
    hub.dispatch("no es json")
    hub.dispatch(json.dumps({"event": {"type": "x"}}))
    assert subscriber.queue.empty()


@pytest.mark.asyncio
async def test_hub_delivers_committed_changes(db_engine: Engine, race_engine: Engine, race_teacher: str) -> None:
    hub = EventHub(_conninfo(db_engine))
    try:
        subscriber = hub.subscribe(race_teacher, frozenset({f"user:{race_teacher}"}))
        other = hub.subscribe("otro", frozenset({"user:otro"}))
        assert await hub.wait_listening(5)
        # Se conectó antes de que la API escuchara: puede haberse perdido algo.
        assert await subscriber.get() == RESYNC
        with Session(race_engine) as db:
            db.add(LinkedAccount(user_id=race_teacher, provider="isard"))
            db.commit()
        event = await asyncio.wait_for(subscriber.get(), 5)
        assert event == {"type": "linked_account.changed", "provider": "isard"}
        assert await other.get() == RESYNC and other.queue.empty()
    finally:
        await hub.stop()


# ── GET /events ───────────────────────────────────────────────────────────────


class _QuietHub(EventHub):
    """Hub sin PostgreSQL: siempre «escuchando», sin eventos."""

    def __init__(self) -> None:
        super().__init__()
        self.on_wait: Callable[[], None] = lambda: None

    def _ensure_started(self) -> None:
        pass

    async def wait_listening(self, timeout: float) -> bool:  # noqa: ASYNC109 - misma firma que EventHub
        self.on_wait()
        return True


def _chunks(seconds: float, hub: EventHub, subscriber: Subscriber) -> list[str]:
    async def collect() -> list[str]:
        return [c async for c in events_router.stream(hub, subscriber, seconds, "1.0.0")]

    return asyncio.run(collect())


def test_stream_says_hello_pings_and_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events_router, "PING_SECONDS", 0.1)
    hub = _QuietHub()
    subscriber = hub.subscribe("u", frozenset({"user:u"}))
    subscriber.put({"type": "reservation.changed", "reservation_id": "r1"})

    chunks = _chunks(0.35, hub, subscriber)
    assert chunks[0] == 'data: {"type": "hello", "version": "1.0.0"}\n\n'
    assert chunks[1] == 'data: {"type": "reservation.changed", "reservation_id": "r1"}\n\n'
    assert set(chunks[2:]) == {": ping\n\n"} and len(chunks[2:]) >= 2
    assert not hub._subscribers  # al acabar deja de recibir


def test_streams_end_when_the_api_shuts_down() -> None:
    hub = _QuietHub()
    open_ = hub.subscribe("u", frozenset({"user:u"}))
    hub.close_all()
    late = hub.subscribe("u", frozenset({"user:u"}))
    for subscriber in (open_, late):
        subscriber.put({"type": "x"})
        assert _chunks(60, hub, subscriber) == ['data: {"type": "hello", "version": "1.0.0"}\n\n']


def test_stream_lifetime_never_outlives_the_token() -> None:
    now = datetime.now(UTC)
    assert 540 <= events_router.lifetime(None, now) <= 600
    assert 540 <= events_router.lifetime(now + timedelta(hours=1), now) <= 600
    assert events_router.lifetime(now + timedelta(seconds=30), now) == pytest.approx(30)
    assert events_router.lifetime(now - timedelta(seconds=5), now) == 0


def test_stream_does_not_hold_a_database_connection(
    db_engine: Engine, race_teacher: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_engine(db_engine.url)
    hub = _QuietHub()
    checked_out: list[int] = []
    hub.on_wait = lambda: checked_out.append(engine.pool.checkedout())
    monkeypatch.setattr(events_router, "hub", hub)
    monkeypatch.setattr(events_router, "MAX_LIFETIME_SECONDS", 0.2)

    def _get_db() -> Generator[Session, None, None]:
        db = Session(engine)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/events", headers={"Authorization": f"Bearer {create_access_token(race_teacher)}"}
            )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    assert response.text.startswith('data: {"type": "hello"')
    assert checked_out == [0]


def test_hello_and_health_carry_the_deployed_version(
    client: TestClient, make_user, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La web compara esta versión con la de su bundle (ver «Aviso de nueva versión»)."""
    monkeypatch.setattr(settings, "remaket_version", "1a2b3c4d5e6f")
    monkeypatch.setattr(events_router, "hub", _QuietHub())
    monkeypatch.setattr(events_router, "MAX_LIFETIME_SECONDS", 0.1)
    response = client.get("/events", headers=auth_headers(make_user(email="v@x.local")))
    assert response.text.startswith('data: {"type": "hello", "version": "1a2b3c4d5e6f"}\n\n')
    assert client.get("/health").json() == {"status": "ok", "version": "1a2b3c4d5e6f"}


def test_stream_requires_a_valid_token(client: TestClient) -> None:
    assert client.get("/events").status_code == 401
    assert client.get("/events", headers={"Authorization": "Bearer inventado"}).status_code == 401


def test_streams_are_limited_per_user(
    client: TestClient, make_user, auth_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    student = make_user(email="s@x.local")
    hub = _QuietHub()
    monkeypatch.setattr(events_router, "hub", hub)
    for _ in range(MAX_STREAMS_PER_USER):
        hub.subscribe(student.id, frozenset())
    response = client.get("/events", headers=auth_headers(student))
    assert response.status_code == 429
