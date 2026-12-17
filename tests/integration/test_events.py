"""Actualización en tiempo real: ``GET /api/events`` a través de nginx.

El stream se abre como lo hará el navegador (``fetch`` con ``Authorization``)
y se lee en segundo plano. Que ``hello`` llegue al momento prueba también que
nginx no acumula la respuesta en su búfer.
"""

from __future__ import annotations

import json
import queue
import re
import threading
import time
from collections.abc import Callable, Iterator

import httpx
import pytest

from conftest import BASE_URL, Api, World, expect, unique
from test_gateways import HEARTBEAT, _enroll
from test_isard import WORKER_TIMEOUT, create_template, eventually, linked_teacher, mockup_body

Event = dict
Match = Callable[[Event], bool]


class Stream:
    """Un stream de eventos abierto, leído en un hilo aparte."""

    def __init__(self, api: Api) -> None:
        self._client = httpx.Client(timeout=httpx.Timeout(10, read=60))
        self._request = self._client.stream(
            "GET", f"{BASE_URL}/api/events", headers={"Authorization": f"Bearer {api.token}"}
        )
        self.response = self._request.__enter__()
        self._events: queue.Queue[Event] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for line in self.response.iter_lines():
                if line.startswith("data: "):
                    self._events.put(json.loads(line[len("data: "):]))
        except (httpx.HTTPError, RuntimeError):
            pass  # el test ha cerrado el stream

    def wait_for(self, match: Match, timeout: float = 5) -> Event:
        deadline = time.monotonic() + timeout
        seen = []
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                event = self._events.get(timeout=remaining)
            except queue.Empty:
                break
            if match(event):
                return event
            seen.append(event)
        raise AssertionError(f"No ha llegado el evento esperado en {timeout} s; llegaron: {seen}")

    def assert_none(self, match: Match, wait: float = 2) -> None:
        deadline = time.monotonic() + wait
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                event = self._events.get(timeout=remaining)
            except queue.Empty:
                return
            assert not match(event), f"No debería haber llegado {event}"

    def settle(self, wait: float = 1) -> None:
        """Descarta lo que llegue en ``wait`` s: avisos de cambios anteriores a abrir el stream."""
        self.assert_none(lambda _e: False, wait)

    def close(self) -> None:
        self._request.__exit__(None, None, None)
        self._client.close()


@pytest.fixture()
def open_stream() -> Iterator[Callable[[Api], Stream]]:
    streams: list[Stream] = []

    def _open(api: Api) -> Stream:
        stream = Stream(api)
        assert stream.response.status_code == 200
        assert stream.response.headers["content-type"].startswith("text/event-stream")
        # Sin búfer en nginx, el saludo llega al momento.
        assert stream.wait_for(lambda e: e["type"] == "hello", timeout=3)["version"]
        streams.append(stream)
        return stream

    yield _open
    for stream in streams:
        stream.close()


def test_the_web_and_the_api_are_the_same_version(world: World) -> None:
    """La web avisa de una versión nueva si el ``hello`` no trae la de su bundle.

    Con el mismo build no debe avisar: la versión del bundle (``<meta>`` de
    ``index.html``), la de ``/api/health`` y la del ``hello`` son la misma.
    """
    page = httpx.get(f"{BASE_URL}/", timeout=10)
    assert page.headers["cache-control"].startswith("no-store")  # al recargar llega el bundle nuevo
    bundle = re.search(r'<meta name="remaket-version" content="([^"]+)"', page.text)
    assert bundle, "index.html no lleva la versión del bundle"
    health = httpx.get(f"{BASE_URL}/api/health", timeout=10).json()
    stream = Stream(world.student(world.center()).api)
    try:
        hello = stream.wait_for(lambda e: e["type"] == "hello", timeout=3)
    finally:
        stream.close()
    assert bundle.group(1) == health["version"] == hello["version"]
    assert bundle.group(1) not in ("", "%VITE_APP_VERSION%")


def test_a_screen_of_an_old_bundle_is_not_found() -> None:
    """Tras un despliegue, el código de una pantalla del bundle anterior da 404.

    No debe llegar ``index.html`` en su lugar (la ruta comodín de la SPA): el
    import fallaría con otro error, que la web no reconocería para cargar de
    cero la pantalla de destino.
    """
    response = httpx.get(f"{BASE_URL}/assets/ProfilePage-noexiste.js", timeout=10)
    assert response.status_code == 404
    assert "<div id=\"app\"" not in response.text


def test_stream_needs_a_session(anonymous: Api) -> None:
    assert anonymous.get("/events").status_code == 401


def test_a_new_reservation_arrives_to_the_student_and_the_teachers(
    world: World, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher, outsider = world.teacher(center), world.teacher(other)
    student = world.student(center)
    mockup = world.mockup(teacher)
    slot = world.slot(teacher, mockup["id"])

    streams = {who.email: open_stream(who.api) for who in (teacher, outsider, student)}
    reservation = world.reserve(student, slot["id"])

    def changed(e: Event) -> bool:
        return e == {"type": "reservation.changed", "reservation_id": reservation["id"]}

    streams[student.email].wait_for(changed)
    streams[teacher.email].wait_for(changed)
    streams[outsider.email].assert_none(changed)


def test_gateway_heartbeat_reaches_admins_and_the_center_teachers_only(
    world: World, admin: Api, anonymous: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher, outsider = world.teacher(center), world.teacher(other)
    created = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)
    gateway_id = created["gateway"]["id"]
    agent = Api(_enroll(anonymous, created["command"]))
    # En línea y con su grupo de IsardVDI antes de abrir los streams: así ni
    # gateway-monitor-worker (al marcarlo sin conexión) ni isard-worker (al crear
    # el grupo) avisan de algo durante el test.
    expect(agent.post("/gateways/heartbeat", json=HEARTBEAT), 200)
    eventually(
        lambda: expect(admin.get(f"/gateways/{gateway_id}/isard"), 200)["isard_synced"],
        "isard-worker crea el grupo del gateway",
    )

    streams = {"admin": open_stream(admin), "teacher": open_stream(teacher.api), "outsider": open_stream(outsider.api)}

    def changed(e: Event) -> bool:
        return e == {"type": "gateway.changed", "gateway_id": gateway_id}

    # El último aviso puede llegar justo después de abrir los streams.
    for stream in streams.values():
        stream.settle()

    # Misma insignia con otra telemetría: no avisa.
    expect(agent.post("/gateways/heartbeat", json={**HEARTBEAT, "uptime": 999, "cpu-load": 40}), 200)
    streams["admin"].assert_none(changed)

    # Se cae el túnel (handshake antiguo): cambia la insignia.
    stale = {**HEARTBEAT, "wireguard": [{"interface": "wg-isard", "last-handshake": 600}]}
    expect(agent.post("/gateways/heartbeat", json=stale), 200)
    streams["admin"].wait_for(changed)
    streams["teacher"].wait_for(changed)
    streams["outsider"].assert_none(changed)


def test_new_devices_reach_admins_and_the_center_teachers_only(
    world: World, admin: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher, outsider = world.teacher(center), world.teacher(other)
    mockup = world.mockup(teacher)
    streams = {"admin": open_stream(admin), "teacher": open_stream(teacher.api), "outsider": open_stream(outsider.api)}

    # Un equipo más en la maqueta: cambia cuántos cuentan los gateways y las maquetas del centro.
    network = {
        "subnet": "192.168.0.0/24", "router_ip": "192.168.0.254", "dhcp_enabled": False,
        "dhcp_start": "192.168.0.100", "dhcp_end": "192.168.0.150",
        "devices": [{"name": "PLC", "ip": "192.168.0.10"}],
    }
    expect(teacher.api.patch(f"/mockups/manage/{mockup['id']}", json=mockup_body(mockup, network=network)), 200)

    def changed(e: Event) -> bool:
        return e == {"type": "mockup.devices_changed", "mockup_id": mockup["id"]}

    streams["admin"].wait_for(changed)
    streams["teacher"].wait_for(changed)
    streams["outsider"].assert_none(changed)



def test_editing_a_mockup_reaches_admins_and_its_center_only(
    world: World, admin: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher, outsider = world.teacher(center), world.teacher(other)
    student = world.student(center)
    mockup = world.mockup(teacher)
    streams = {
        "admin": open_stream(admin),
        "teacher": open_stream(teacher.api),
        "outsider": open_stream(outsider.api),
        "student": open_stream(student.api),
    }

    renamed = {**mockup, "translations": [{**t, "name": f"{t['name']} 2"} for t in mockup["translations"]]}
    expect(teacher.api.patch(f"/mockups/manage/{mockup['id']}", json=mockup_body(renamed)), 200)

    def changed(e: Event) -> bool:
        return e == {"type": "mockup.changed", "mockup_id": mockup["id"]}

    streams["admin"].wait_for(changed)
    streams["teacher"].wait_for(changed)
    streams["outsider"].assert_none(changed)
    streams["student"].assert_none(changed, wait=0.5)


def test_slots_and_their_occupancy_reach_every_session(
    world: World, anonymous: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher = world.teacher(center)
    student, foreign_student = world.student(center), world.student(other)
    mockup = world.mockup(teacher)
    streams = {"student": open_stream(student.api), "foreign": open_stream(foreign_student.api)}

    def changed(e: Event) -> bool:
        return e == {"type": "slots.changed", "mockup_id": mockup["id"]}

    # Una franja nueva: el calendario lo ve cualquiera con sesión.
    slot = world.slot(teacher, mockup["id"], capacity=2)
    streams["student"].wait_for(changed)
    streams["foreign"].wait_for(changed)

    # Una reserva ocupa una plaza: avisa también a quien no puede ver la reserva,
    # sin más datos que el id de la maqueta.
    world.reserve(student, slot["id"])
    streams["foreign"].wait_for(changed)
    streams["foreign"].assert_none(lambda e: e["type"] == "reservation.changed")


def test_a_new_student_reaches_admins_and_the_center_teachers_only(
    world: World, admin: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    teacher, outsider = world.teacher(center), world.teacher(other)
    streams = {"admin": open_stream(admin), "teacher": open_stream(teacher.api), "outsider": open_stream(outsider.api)}

    student = world.student(center)

    def changed(e: Event) -> bool:
        return e == {"type": "user.changed", "user_id": student.id}

    streams["admin"].wait_for(changed)
    streams["teacher"].wait_for(changed)
    streams["outsider"].assert_none(changed)


def test_a_new_isard_template_reaches_the_owners_center(
    world: World, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    owner, colleague = linked_teacher(world, center), world.teacher(center)
    outsider = world.teacher(other)
    streams = {"colleague": open_stream(colleague.api), "outsider": open_stream(outsider.api)}
    for stream in streams.values():
        stream.settle()

    # El profesor crea una plantilla en IsardVDI; isard-worker sincroniza el catálogo.
    create_template(owner, unique("Plantilla"))

    def changed(e: Event) -> bool:
        return e == {"type": "isard_templates.changed"}

    streams["colleague"].wait_for(changed, timeout=WORKER_TIMEOUT)
    streams["outsider"].assert_none(changed)



def test_linked_accounts_reach_the_admins_list(
    world: World, admin: Api, open_stream: Callable[[Api], Stream]
) -> None:
    center, other = world.center(), world.center()
    # Ya vinculado: sus propios avisos no se cruzan con los del alta de abajo.
    outsider = linked_teacher(world, other)
    streams = {"admin": open_stream(admin), "outsider": open_stream(outsider.api)}
    for stream in streams.values():
        stream.settle()

    # Alta de un profesor: su contraseña va a la cola e isard-worker crea la cuenta.
    teacher = world.teacher(center)

    def changed(e: Event) -> bool:
        return e == {"type": "linked_account.changed", "provider": "isard"}

    streams["admin"].wait_for(changed)
    streams["outsider"].assert_none(changed)

    def linked_in_the_list() -> bool:
        users = expect(admin.get("/users/manage"), 200)
        [account] = next(u for u in users if u["id"] == teacher.id)["linked_accounts"]
        return account["status"] == "LINKED" and not account["syncing"]

    eventually(linked_in_the_list, "cuenta del profesor vinculada en la lista de usuarios")
