"""Gateways: alta con código de un solo uso, heartbeats, estado y asignación.

La administración asigna cada gateway a un centro; el profesorado del centro,
a una de sus maquetas (desde la lista de gateways o desde la ficha).
"""

import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.integrations import routeros
from app.models import Gateway, Reservation
from app.models.enums import ReservationStatus, Role

HEARTBEAT = {
    "serial": "HGX1234ABCD",
    "model": "E60iUGS",
    "version": "7.25.2",
    "uptime": 3600,
    "cpu-load": 3,
    "free-memory": 150_000_000,
    "wan-address": "172.16.4.37/24",
    "wireguard": [{"interface": "wg-isard", "last-handshake": 30}],
    "agent-version": 1,
}


@pytest.fixture()
def world(make_center, make_user, make_slot):
    center = make_center()
    other = make_center(name="Otro", code="OTRO")
    admin = make_user(email="admin@x.local", role=Role.ADMIN)
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    colleague = make_user(email="t2@x.local", role=Role.TEACHER, training_center_id=center.id)
    outsider = make_user(email="o@x.local", role=Role.TEACHER, training_center_id=other.id)
    mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id, name="PLC")
    robot, _ = make_slot(training_center_id=center.id, created_by_id=teacher.id, name="Robot")
    foreign, _ = make_slot(training_center_id=other.id, created_by_id=outsider.id, name="Ajena")
    return {
        "center": center, "other": other, "admin": admin, "teacher": teacher,
        "colleague": colleague, "outsider": outsider, "mockup": mockup, "slot": slot,
        "robot": robot, "foreign": foreign,
    }


def _create(client: TestClient, headers: dict, **body) -> dict:
    response = client.post("/gateways", json={"name": "hex-01", **body}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _token(command: str) -> str:
    match = re.search(r"/gateways/enroll/([A-Za-z0-9_-]+)\"", command)
    assert match, command
    return match.group(1)


def _enroll(client: TestClient, command: str) -> str:
    """Hace de gateway: canjea el código y devuelve el secreto del agente."""
    response = client.get(f"/gateways/enroll/{_token(command)}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")
    match = re.search(r'name=remaket-secret [^\n]*source="([A-Za-z0-9_-]+)"', response.text)
    assert match, response.text
    return match.group(1)


def _beat(client: TestClient, secret: str, body: dict | None = None):
    return client.post(
        "/gateways/heartbeat",
        json=HEARTBEAT if body is None else body,
        headers={"Authorization": f"Bearer {secret}"},
    )


def _assign(client: TestClient, headers: dict, gateway_id: str, mockup_id: str | None):
    return client.put(
        f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": mockup_id}, headers=headers
    )


def _mockup_payload(name: str, gateway_id: str | None) -> dict:
    return {
        "translations": [
            {"language": "ES", "name": name, "short_description": "c", "description": "d"}
        ],
        "gateway_id": gateway_id,
    }


# ── Alta y heartbeats ─────────────────────────────────────────────────────────


def test_full_lifecycle_from_creation_to_online(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin, training_center_id=world["center"].id)

    assert created["gateway"]["connection"] == "PENDING"
    assert created["gateway"]["training_center_name"] == "Centro Demo"
    assert created["gateway"]["mockup_id"] is None
    assert created["command"].startswith('/tool fetch url="http://localhost:3003/api/gateways/enroll/')
    assert created["command"].endswith("/import remaket.rsc; /file remove remaket.rsc")

    secret = _enroll(client, created["command"])
    response = _beat(client, secret)
    assert response.status_code == 200, response.text
    assert response.json()["interval"] == 60
    assert len(response.json()["config"]) == 16

    [gateway] = client.get("/gateways", headers=admin).json()
    assert gateway["connection"] == "ONLINE"
    assert gateway["tunnel"] == "UP"
    assert gateway["serial"] == "HGX1234ABCD"
    assert gateway["routeros_version"] == "7.25.2"
    assert gateway["wan_address"] == "172.16.4.37/24"
    assert gateway["enrollment_expires_at"] is None
    assert gateway["agent_outdated"] is False
    # Un agente con una versión anterior a la actual aparece como antiguo.
    old = _beat(client, secret, {**HEARTBEAT, "agent-version": routeros.AGENT_VERSION - 1})
    assert old.status_code == 200
    [gateway] = client.get("/gateways", headers=admin).json()
    assert gateway["agent_outdated"] is True


def test_a_gateway_can_be_created_without_center(client, world, auth_headers) -> None:
    created = _create(client, auth_headers(world["admin"]))
    assert created["gateway"]["training_center_id"] is None


def test_enrollment_code_is_single_use(client, world, auth_headers) -> None:
    created = _create(client, auth_headers(world["admin"]))
    _enroll(client, created["command"])

    again = client.get(f"/gateways/enroll/{_token(created['command'])}")
    assert again.status_code == 404


def test_expired_enrollment_code_is_rejected(client, world, auth_headers, db_session: Session) -> None:
    created = _create(client, auth_headers(world["admin"]))
    gateway = db_session.get(Gateway, created["gateway"]["id"])
    gateway.enrollment_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    assert client.get(f"/gateways/enroll/{_token(created['command'])}").status_code == 404


def test_secrets_are_stored_only_as_hashes(client, world, auth_headers, db_session: Session) -> None:
    created = _create(client, auth_headers(world["admin"]))
    token = _token(created["command"])
    gateway = db_session.get(Gateway, created["gateway"]["id"])
    assert token not in (gateway.enrollment_token_hash or "")

    secret = _enroll(client, created["command"])
    db_session.refresh(gateway)
    assert gateway.secret_hash and secret not in gateway.secret_hash
    assert gateway.enrollment_token_hash is None


@pytest.mark.parametrize("authorization", [None, "Bearer ", "Bearer desconocido", "Basic abc"])
def test_heartbeat_rejects_unknown_gateways(client, world, authorization) -> None:
    headers = {"Authorization": authorization} if authorization else {}
    response = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_new_code_reenrolls_and_retires_the_old_secret(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin)
    old_secret = _enroll(client, created["command"])

    renewed = client.post(f"/gateways/{created['gateway']['id']}/enrollment", headers=admin)
    assert renewed.status_code == 200
    # Hasta usar el código nuevo, el gateway sigue funcionando con su secreto.
    assert _beat(client, old_secret).status_code == 200

    new_secret = _enroll(client, renewed.json()["command"])
    assert _beat(client, old_secret).status_code == 401
    assert _beat(client, new_secret).status_code == 200


def test_deleting_a_gateway_revokes_it(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin)
    secret = _enroll(client, created["command"])

    assert client.delete(f"/gateways/{created['gateway']['id']}", headers=admin).status_code == 204
    assert _beat(client, secret).status_code == 401


def test_gateway_without_wireguard_and_silent_gateway(
    client, world, auth_headers, db_session: Session
) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin)
    secret = _enroll(client, created["command"])
    assert _beat(client, secret, {**HEARTBEAT, "wireguard": []}).status_code == 200
    [gateway] = client.get("/gateways", headers=admin).json()
    assert (gateway["connection"], gateway["tunnel"]) == ("ONLINE", "NOT_CONFIGURED")

    row = db_session.get(Gateway, created["gateway"]["id"])
    row.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()
    [gateway] = client.get("/gateways", headers=admin).json()
    assert (gateway["connection"], gateway["tunnel"]) == ("OFFLINE", "UNKNOWN")


def _silent_for(db_session: Session, gateway_id: str, seconds: int) -> None:
    row = db_session.get(Gateway, gateway_id)
    row.last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    db_session.commit()


def _connection(client: TestClient, headers: dict) -> str:
    return client.get("/gateways", headers=headers).json()[0]["connection"]


def test_heartbeat_interval_per_gateway(client, world, auth_headers, db_session: Session) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin, heartbeat_interval=300)
    gateway_id = created["gateway"]["id"]
    assert created["gateway"]["heartbeat_interval"] == 300
    assert created["gateway"]["heartbeat_interval_default"] == 60
    # El alta ya instala el scheduler con el intervalo del gateway.
    enrollment = client.get(f"/gateways/enroll/{_token(created['command'])}").text
    assert "interval=300s" in enrollment
    secret = re.search(r'name=remaket-secret [^\n]*source="([A-Za-z0-9_-]+)"', enrollment).group(1)
    assert _beat(client, secret).json()["interval"] == 300
    _silent_for(db_session, gateway_id, 600)
    assert _connection(client, admin) == "ONLINE"

    # Editar sin enviar el intervalo no lo cambia; enviarlo nulo vuelve al global.
    edit = client.patch(f"/gateways/{gateway_id}", json={"name": "hex-01"}, headers=admin)
    assert edit.json()["heartbeat_interval"] == 300
    edit = client.patch(
        f"/gateways/{gateway_id}", json={"name": "hex-01", "heartbeat_interval": None}, headers=admin
    )
    assert edit.json()["heartbeat_interval"] is None

    # Hasta su siguiente heartbeat, el gateway sigue con 5 minutos: no se da por desconectado.
    _silent_for(db_session, gateway_id, 600)
    assert _connection(client, admin) == "ONLINE"
    # El que recibe el cambio aún puede tardar los 5 minutos de antes.
    assert _beat(client, secret).json()["interval"] == 60
    _silent_for(db_session, gateway_id, 600)
    assert _connection(client, admin) == "ONLINE"
    # A partir del siguiente, ya con 1 minuto.
    assert _beat(client, secret).json()["interval"] == 60
    _silent_for(db_session, gateway_id, 600)
    assert _connection(client, admin) == "OFFLINE"


@pytest.mark.parametrize("interval", [0, 10, 45, 3600])
def test_only_listed_heartbeat_intervals_are_accepted(client, world, auth_headers, interval: int) -> None:
    response = client.post(
        "/gateways", json={"name": "hex-01", "heartbeat_interval": interval}, headers=auth_headers(world["admin"])
    )
    assert response.status_code == 422


def test_stale_handshake_means_tunnel_down(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    secret = _enroll(client, _create(client, admin)["command"])
    stale = {**HEARTBEAT, "wireguard": [{"interface": "wg-isard", "last-handshake": None}]}
    assert _beat(client, secret, stale).status_code == 200
    assert client.get("/gateways", headers=admin).json()[0]["tunnel"] == "DOWN"

    stale["wireguard"] = [{"interface": "wg-isard", "last-handshake": 600}]
    assert _beat(client, secret, stale).status_code == 200
    assert client.get("/gateways", headers=admin).json()[0]["tunnel"] == "DOWN"


def test_heartbeat_validates_the_report(client, world, auth_headers) -> None:
    secret = _enroll(client, _create(client, auth_headers(world["admin"]))["command"])
    assert _beat(client, secret, {**HEARTBEAT, "cpu-load": 500}).status_code == 422
    # Campos desconocidos (agentes más nuevos) se ignoran.
    assert _beat(client, secret, {**HEARTBEAT, "nuevo": 1}).status_code == 200


# ── Administración: nombre y centro ───────────────────────────────────────────


@pytest.mark.parametrize("name", ["hex 01", "año-01", 'hex"01', "hex/01", "-hex", ""])
def test_names_with_spaces_or_odd_characters_are_rejected(client, world, auth_headers, name: str) -> None:
    # Van en nombres de IsardVDI y en el nombre de fichero de las copias.
    admin = auth_headers(world["admin"])
    assert client.post("/gateways", json={"name": name}, headers=admin).status_code == 422


def test_names_are_unique_and_centers_must_exist(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    _create(client, admin)
    assert client.post("/gateways", json={"name": "hex-01"}, headers=admin).status_code == 409
    unknown = client.post(
        "/gateways", json={"name": "hex-02", "training_center_id": "nope"}, headers=admin
    )
    assert unknown.status_code == 404


def test_admin_cannot_assign_mockups(client, world, auth_headers) -> None:
    response = client.post(
        "/gateways",
        json={"name": "hex-01", "mockup_id": world["mockup"].id},
        headers=auth_headers(world["admin"]),
    )
    assert response.status_code == 422


def test_moving_a_gateway_to_another_center_frees_its_mockup(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    assert _assign(client, auth_headers(world["teacher"]), gateway_id, world["robot"].id).status_code == 200

    moved = client.patch(
        f"/gateways/{gateway_id}",
        json={"name": "hex-01", "training_center_id": world["other"].id},
        headers=admin,
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["mockup_id"] is None
    assert moved.json()["training_center_name"] == "Otro"

    # Renombrar sin cambiar de centro conserva la maqueta.
    teacher_b = auth_headers(world["outsider"])
    assert _assign(client, teacher_b, gateway_id, world["foreign"].id).status_code == 200
    renamed = client.patch(
        f"/gateways/{gateway_id}",
        json={"name": "hex-01b", "training_center_id": world["other"].id},
        headers=admin,
    )
    assert renamed.json()["mockup_id"] == world["foreign"].id


def test_only_admins_manage_gateways(client, world, auth_headers) -> None:
    teacher = auth_headers(world["teacher"])
    assert client.get("/gateways", headers=teacher).status_code == 403
    assert client.post("/gateways", json={"name": "x"}, headers=teacher).status_code == 403


# ── Profesorado: gateways del centro ──────────────────────────────────────────


def test_teachers_list_only_their_center_gateways(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    _create(client, admin, name="hex-01", training_center_id=world["center"].id)
    _create(client, admin, name="hex-02", training_center_id=world["other"].id)
    _create(client, admin, name="hex-03")

    listed = client.get("/gateways/center", headers=auth_headers(world["colleague"])).json()
    assert [(g["name"], g["connection"], g["mockup_id"]) for g in listed] == [
        ("hex-01", "PENDING", None)
    ]
    # Solo el estado: nada de serie, IP pública ni centro.
    assert set(listed[0]) == {
        "id", "name", "connection", "tunnel", "last_seen_at", "tunnel_handshake_at",
        "mockup_id", "mockup_name", "devices_up", "devices_total",
    }
    assert client.get("/gateways/center", headers=admin).status_code == 403


def test_teachers_assign_and_release_gateways(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    teacher = auth_headers(world["colleague"])

    assigned = _assign(client, teacher, gateway_id, world["mockup"].id)
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["mockup_name"] == "PLC"
    # Pasarlo a otra maqueta del centro.
    moved = _assign(client, teacher, gateway_id, world["robot"].id)
    assert moved.json()["mockup_id"] == world["robot"].id
    released = _assign(client, teacher, gateway_id, None)
    assert released.json()["mockup_id"] is None


def test_assignment_stays_within_the_center(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    mine = _create(client, admin, name="hex-01", training_center_id=world["center"].id)["gateway"]["id"]
    theirs = _create(client, admin, name="hex-02", training_center_id=world["other"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])

    assert _assign(client, teacher, theirs, world["mockup"].id).status_code == 404
    assert _assign(client, teacher, mine, world["foreign"].id).status_code == 404
    assert _assign(client, teacher, mine, "nope").status_code == 404


def test_a_mockup_has_at_most_one_gateway(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    first = _create(client, admin, name="hex-01", training_center_id=world["center"].id)["gateway"]["id"]
    second = _create(client, admin, name="hex-02", training_center_id=world["center"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])

    assert _assign(client, teacher, first, world["mockup"].id).status_code == 200
    taken = _assign(client, teacher, second, world["mockup"].id)
    assert taken.status_code == 409
    assert "hex-01" in taken.json()["detail"]


def test_gateway_cannot_leave_a_mockup_during_a_reservation(
    client, world, auth_headers, db_session: Session
) -> None:
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])
    assert _assign(client, teacher, gateway_id, world["mockup"].id).status_code == 200

    # Reserva en curso: la franja empezó hace 10 minutos.
    slot = world["slot"]
    slot.starts_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    slot.ends_at = datetime.now(timezone.utc) + timedelta(minutes=50)
    db_session.add(
        Reservation(
            mockup_id=world["mockup"].id, slot_id=slot.id, student_id=world["colleague"].id,
            status=ReservationStatus.CONFIRMED,
        )
    )
    db_session.commit()

    busy = _assign(client, teacher, gateway_id, world["robot"].id)
    assert busy.status_code == 409
    assert "reserva en curso" in busy.json()["detail"]
    assert _assign(client, teacher, gateway_id, None).status_code == 409
    assert client.delete(f"/gateways/{gateway_id}", headers=admin).status_code == 409


def test_no_gateway_is_added_to_a_mockup_during_a_reservation(
    client, world, auth_headers, db_session: Session
) -> None:
    """La máquina ya creada no recibiría el permiso de la VPN hasta reiniciarse."""
    admin = auth_headers(world["admin"])
    gateway_id = _create(client, admin, training_center_id=world["center"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])
    slot = world["slot"]
    slot.starts_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    slot.ends_at = datetime.now(timezone.utc) + timedelta(minutes=50)
    db_session.add(
        Reservation(
            mockup_id=world["mockup"].id, slot_id=slot.id, student_id=world["colleague"].id,
            status=ReservationStatus.CONFIRMED,
        )
    )
    db_session.commit()

    busy = _assign(client, teacher, gateway_id, world["mockup"].id)
    assert busy.status_code == 409 and "reserva en curso" in busy.json()["detail"]
    form = client.patch(
        f"/mockups/manage/{world['mockup'].id}", json=_mockup_payload("PLC", gateway_id), headers=teacher
    )
    assert form.status_code == 409
    # A otra maqueta del centro, sin reserva en curso, sí.
    assert _assign(client, teacher, gateway_id, world["robot"].id).status_code == 200


# ── Profesorado: gateway desde la ficha de la maqueta ─────────────────────────


def test_mockup_form_sets_and_changes_the_gateway(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    first = _create(client, admin, name="hex-01", training_center_id=world["center"].id)["gateway"]["id"]
    second = _create(client, admin, name="hex-02", training_center_id=world["center"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])

    # Al crear la maqueta ya se puede elegir el gateway.
    created = client.post("/mockups/manage", json=_mockup_payload("Nueva", first), headers=teacher)
    assert created.status_code == 201, created.text
    assert created.json()["gateway"]["id"] == first
    mockup_id = created.json()["id"]

    changed = client.patch(f"/mockups/manage/{mockup_id}", json=_mockup_payload("Nueva", second), headers=teacher)
    assert changed.json()["gateway"]["id"] == second
    # El anterior queda libre.
    listed = {g["id"]: g["mockup_id"] for g in client.get("/gateways/center", headers=teacher).json()}
    assert listed == {first: None, second: mockup_id}

    cleared = client.patch(f"/mockups/manage/{mockup_id}", json=_mockup_payload("Nueva", None), headers=teacher)
    assert cleared.json()["gateway"] is None


def test_mockup_form_only_takes_free_gateways_of_the_center(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    busy = _create(client, admin, name="hex-01", training_center_id=world["center"].id)["gateway"]["id"]
    foreign = _create(client, admin, name="hex-02", training_center_id=world["other"].id)["gateway"]["id"]
    teacher = auth_headers(world["teacher"])
    assert _assign(client, teacher, busy, world["robot"].id).status_code == 200

    taken = client.post("/mockups/manage", json=_mockup_payload("A", busy), headers=teacher)
    assert taken.status_code == 409
    other = client.post("/mockups/manage", json=_mockup_payload("B", foreign), headers=teacher)
    assert other.status_code == 404


def test_teachers_of_the_center_see_the_gateway_status(client, world, auth_headers) -> None:
    admin = auth_headers(world["admin"])
    created = _create(client, admin, training_center_id=world["center"].id)
    secret = _enroll(client, created["command"])
    _beat(client, secret)
    mockup_id = world["mockup"].id
    teacher = auth_headers(world["teacher"])
    _assign(client, teacher, created["gateway"]["id"], mockup_id)

    detail = client.get(f"/mockups/manage/{mockup_id}", headers=teacher).json()
    assert detail["gateway"]["connection"] == "ONLINE"
    assert detail["gateway"]["tunnel"] == "UP"
    assert set(detail["gateway"]) == {
        "id", "name", "connection", "tunnel", "last_seen_at", "tunnel_handshake_at",
        "devices_up", "devices_total",
    }
    summaries = {s["id"]: s for s in client.get("/mockups/manage", headers=teacher).json()}
    assert summaries[mockup_id]["gateway"]["connection"] == "ONLINE"

    outsider = auth_headers(world["outsider"])
    assert client.get(f"/mockups/manage/{mockup_id}", headers=outsider).status_code == 403


def test_mockups_without_gateway_report_none(client, world, auth_headers) -> None:
    detail = client.get(
        f"/mockups/manage/{world['mockup'].id}", headers=auth_headers(world["teacher"])
    ).json()
    assert detail["gateway"] is None


def test_gateway_api_url_setting_is_used_in_commands_and_scripts(
    client, world, auth_headers, monkeypatch
) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "gateway_api_url", "http://10.0.2.2:3003/api")
    created = _create(client, auth_headers(world["admin"]))
    assert 'url="http://10.0.2.2:3003/api/gateways/enroll/' in created["command"]
    script = client.get(f"/gateways/enroll/{_token(created['command'])}").text
    assert ":local api \\\"http://10.0.2.2:3003/api\\\"" in script
