"""Red local de las maquetas: la define el profesorado y la aplica su gateway."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Reservation, User
from app.models.enums import ReservationStatus, Role
from tests.test_api_gateways import HEARTBEAT, _create, _enroll

NETWORK = {
    "subnet": "192.168.0.0/24",
    "router_ip": "192.168.0.254",
    "dhcp_enabled": True,
    "dhcp_start": "192.168.0.100",
    "dhcp_end": "192.168.0.150",
    "devices": [{"name": "PLC S7-1200", "ip": "192.168.0.10"}, {"name": "Cámara", "ip": "192.168.0.20"}],
}


@pytest.fixture()
def world(make_center, make_user, make_slot, auth_headers):
    center = make_center()
    admin = make_user(email="admin@x.local", role=Role.ADMIN)
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    student = make_user(email="s@x.local", training_center_id=center.id)
    mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id, name="PLC")
    return {
        "center": center, "admin": auth_headers(admin), "teacher": auth_headers(teacher),
        "student": auth_headers(student), "mockup": mockup, "slot": slot,
    }


def _body(gateway_id: str | None = None, **network) -> dict:
    # La ficha es un reemplazo completo: sin gateway_id, la maqueta se queda sin gateway.
    return {
        "translations": [{"language": "ES", "name": "PLC", "short_description": "c", "description": "d"}],
        "gateway_id": gateway_id,
        "network": {**NETWORK, **network},
    }


def _save(client: TestClient, world: dict, **network):
    body = _body(world.get("gateway_id"), **network)
    return client.patch(f"/mockups/manage/{world['mockup'].id}", json=body, headers=world["teacher"])


def _gateway(client: TestClient, world: dict) -> dict:
    """Gateway del centro asignado a la maqueta, dado de alta (con su secreto)."""
    created = _create(client, world["admin"], training_center_id=world["center"].id)
    secret = _enroll(client, created["command"])
    gateway_id = created["gateway"]["id"]
    response = client.put(
        f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": world["mockup"].id}, headers=world["teacher"]
    )
    assert response.status_code == 200, response.text
    world["gateway_id"] = gateway_id
    return {"id": gateway_id, "auth": {"Authorization": f"Bearer {secret}"}}


def test_new_mockups_get_the_factory_network(client: TestClient, world: dict) -> None:
    created = client.post(
        "/mockups/manage",
        json={"translations": _body()["translations"]},
        headers=world["teacher"],
    )
    assert created.status_code == 201, created.text
    assert created.json()["network"] == {
        "subnet": "192.168.88.0/24", "router_ip": "192.168.88.1", "dhcp_enabled": True,
        "dhcp_start": "192.168.88.100", "dhcp_end": "192.168.88.199", "devices": [],
        "published_subnet": None,
    }


def test_teachers_define_the_network_and_see_how_isard_reaches_each_device(
    client: TestClient, world: dict
) -> None:
    saved = _save(client, world)
    assert saved.status_code == 200, saved.text
    network = saved.json()["network"]
    assert (network["subnet"], network["router_ip"]) == ("192.168.0.0/24", "192.168.0.254")
    # Sin gateway, aún no hay dirección publicada.
    assert [d["published_ip"] for d in network["devices"]] == [None, None]

    _gateway(client, world)
    detail = client.get(f"/mockups/manage/{world['mockup'].id}", headers=world["teacher"]).json()
    assert detail["network"]["published_subnet"] == "10.3.0.0/24"
    assert [(d["name"], d["ip"], d["published_ip"]) for d in detail["network"]["devices"]] == [
        ("PLC S7-1200", "192.168.0.10", "10.3.0.10"),
        ("Cámara", "192.168.0.20", "10.3.0.20"),
    ]


@pytest.mark.parametrize(
    ("network", "message"),
    [
        ({"subnet": "8.8.8.0/24"}, "privada"),
        ({"subnet": "192.168.0.0/16"}, "/24"),
        ({"subnet": "192.168.0.1/24"}, "subred IPv4 válida"),
        ({"subnet": "10.1.5.0/24", "router_ip": "10.1.5.1", "dhcp_enabled": False, "devices": []}, "IsardVDI"),
        ({"router_ip": "192.168.1.1"}, "no está en la subred"),
        ({"router_ip": "192.168.0.255"}, "difusión"),
        ({"router_ip": "192.168.0.120"}, "rango DHCP"),
        ({"devices": [{"name": "PLC", "ip": "192.168.0.10"}, {"name": "HMI", "ip": "192.168.0.10"}]}, "misma IP"),
        ({"devices": [{"name": "PLC", "ip": "192.168.0.254"}]}, "misma IP que el gateway"),
        ({"devices": [{"name": "PLC", "ip": "192.168.0.110"}]}, "dentro del rango DHCP"),
        ({"devices": [{"name": "PLC", "ip": "no-es-ip"}]}, "no es una dirección"),
        ({"dhcp_start": "192.168.0.150", "dhcp_end": "192.168.0.100"}, "empieza después"),
    ],
)
def test_invalid_networks_are_rejected(client: TestClient, world: dict, network: dict, message: str) -> None:
    response = _save(client, world, **network)
    assert response.status_code == 400, response.text
    assert message in response.json()["detail"]


def test_the_network_cannot_overlap_the_school_network(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    # El gateway está en la red 192.168.0.0/24 del centro.
    client.post("/gateways/heartbeat", json={**HEARTBEAT, "wan-address": "192.168.0.37/24"}, headers=gateway["auth"])
    response = _save(client, world)
    assert response.status_code == 400
    assert "red del centro" in response.json()["detail"]
    assert _save(client, world, subnet="192.168.5.0/24", router_ip="192.168.5.1",
                 dhcp_start="192.168.5.100", dhcp_end="192.168.5.150",
                 devices=[{"name": "PLC", "ip": "192.168.5.10"}]).status_code == 200


def test_without_dhcp_the_range_is_kept_for_later(client: TestClient, world: dict) -> None:
    _save(client, world)
    saved = _save(client, world, dhcp_enabled=False, dhcp_start="", dhcp_end="")
    assert saved.status_code == 200, saved.text
    network = saved.json()["network"]
    assert (network["dhcp_enabled"], network["dhcp_start"], network["dhcp_end"]) == (
        False, "192.168.0.100", "192.168.0.150",
    )


def test_the_gateway_applies_the_mockup_network(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    before = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"]
    assert _save(client, world).status_code == 200
    after = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"]
    assert after != before

    script = client.get("/gateways/config", headers=gateway["auth"]).text
    assert 'address=192.168.0.254/24 interface="bridge"' in script
    assert '/ip address set [find where interface="bridge" and address!="192.168.0.254/24" and !dynamic]' in script
    assert "/ip pool add name=remaket-lan ranges=192.168.0.100-192.168.0.150" in script
    assert "/ip dhcp-server network add address=192.168.0.0/24 gateway=192.168.0.254" in script
    # Los equipos son información para personas: no cambian la configuración.
    devices_only = _save(client, world, devices=[{"name": "Otro", "ip": "192.168.0.30"}])
    assert devices_only.status_code == 200
    assert client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"] == after


def test_an_unassigned_gateway_applies_the_factory_network(client: TestClient, world: dict, db_session: Session) -> None:
    created = _create(client, world["admin"])
    secret = _enroll(client, created["command"])
    script = client.get("/gateways/config", headers={"Authorization": f"Bearer {secret}"}).text
    assert 'address=192.168.88.1/24 interface="bridge"' in script
    assert "ranges=192.168.88.100-192.168.88.199" in script


def test_network_changes_wait_for_reservations_in_progress(
    client: TestClient, world: dict, db_session: Session
) -> None:
    _gateway(client, world)
    slot = world["slot"]
    slot.starts_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    slot.ends_at = datetime.now(timezone.utc) + timedelta(minutes=50)
    student = db_session.query(User).filter_by(email="s@x.local").one()
    db_session.add(Reservation(mockup_id=world["mockup"].id, slot_id=slot.id, student_id=student.id,
                               status=ReservationStatus.CONFIRMED))
    db_session.commit()

    busy = _save(client, world)
    assert busy.status_code == 409
    assert "reserva en curso" in busy.json()["detail"]
    # Sin cambiar la red (p. ej. solo los textos), se puede guardar.
    unchanged = client.patch(
        f"/mockups/manage/{world['mockup'].id}",
        json={"translations": _body()["translations"], "gateway_id": world["gateway_id"]},
        headers=world["teacher"],
    )
    assert unchanged.status_code == 200, unchanged.text


def test_students_see_the_devices_in_their_reservation(client: TestClient, world: dict) -> None:
    _save(client, world)
    _gateway(client, world)
    reserved = client.post("/reservations", json={"slot_id": world["slot"].id}, headers=world["student"])
    assert reserved.status_code == 201, reserved.text
    [item] = client.get("/reservations/me", headers=world["student"]).json()
    assert item["mockup"]["devices"] == [
        {"name": "PLC S7-1200", "address": "10.3.0.10", "reachable": None},
        {"name": "Cámara", "address": "10.3.0.20", "reachable": None},
    ]
