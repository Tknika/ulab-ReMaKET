"""Estado de los equipos de la maqueta: el gateway les hace ping en cada heartbeat."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.integrations import routeros
from app.models import Gateway, MockupDevice
from tests.test_api_gateways import HEARTBEAT
from tests import test_mockup_network
from tests.test_mockup_network import _gateway, _save

# Mismo escenario que los tests de la red de la maqueta.
world = test_mockup_network.world


def _beat(client: TestClient, gateway: dict, **extra) -> dict:
    response = client.post("/gateways/heartbeat", json={**HEARTBEAT, **extra}, headers=gateway["auth"])
    assert response.status_code == 200, response.text
    return response.json()


def _devices(client: TestClient, world: dict) -> list[tuple[str, bool | None]]:
    detail = client.get(f"/mockups/manage/{world['mockup'].id}", headers=world["teacher"]).json()
    return [(d["name"], d["reachable"]) for d in detail["network"]["devices"]]


def test_the_heartbeat_tells_the_gateway_which_devices_to_check(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    assert _beat(client, gateway)["devices"] == []
    assert _save(client, world).status_code == 200
    assert _beat(client, gateway)["devices"] == ["192.168.0.10", "192.168.0.20"]


def test_teachers_see_which_devices_respond(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    _save(client, world)
    # Sin comprobar aún: sin datos.
    assert _devices(client, world) == [("PLC S7-1200", None), ("Cámara", None)]

    checks = [{"ip": "192.168.0.10", "up": True}, {"ip": "192.168.0.20", "up": False}]
    _beat(client, gateway, devices=checks)
    assert _devices(client, world) == [("PLC S7-1200", True), ("Cámara", False)]

    [summary] = client.get("/mockups/manage", headers=world["teacher"]).json()
    assert (summary["gateway"]["devices_up"], summary["gateway"]["devices_total"]) == (1, 2)
    [listed] = client.get("/gateways/center", headers=world["teacher"]).json()
    assert (listed["devices_up"], listed["devices_total"]) == (1, 2)


def test_old_or_offline_data_is_unknown(client: TestClient, world: dict, db_session: Session) -> None:
    gateway = _gateway(client, world)
    _save(client, world)
    _beat(client, gateway, devices=[{"ip": "192.168.0.10", "up": True}])
    assert _devices(client, world)[0] == ("PLC S7-1200", True)

    device = db_session.query(MockupDevice).filter_by(ip="192.168.0.10").one()
    device.checked_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()
    assert _devices(client, world)[0] == ("PLC S7-1200", None)

    _beat(client, gateway, devices=[{"ip": "192.168.0.10", "up": True}])
    row = db_session.get(Gateway, gateway["id"])
    row.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()
    assert _devices(client, world)[0] == ("PLC S7-1200", None)


def test_unknown_ips_in_the_report_are_ignored(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    _save(client, world)
    _beat(client, gateway, devices=[{"ip": "192.168.0.99", "up": True}])
    assert _devices(client, world) == [("PLC S7-1200", None), ("Cámara", None)]


def test_students_see_whether_devices_respond(client: TestClient, world: dict) -> None:
    gateway = _gateway(client, world)
    _save(client, world)
    _beat(client, gateway, devices=[{"ip": "192.168.0.10", "up": True}, {"ip": "192.168.0.20", "up": False}])
    client.post("/reservations", json={"slot_id": world["slot"].id}, headers=world["student"])
    [item] = client.get("/reservations/me", headers=world["student"]).json()
    assert [(d["name"], d["reachable"]) for d in item["mockup"]["devices"]] == [
        ("PLC S7-1200", True),
        ("Cámara", False),
    ]


def test_the_agent_pings_the_devices_it_was_given() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api")
    assert '[:toarray [$st "remaket-devices"]]' in agent
    assert "[/ping $ip count=1]" in agent
    assert '"devices"=$checks' in agent
    assert '$put "remaket-devices" $joined' in agent
