"""Diagnóstico del túnel caído: causa probable y pruebas para la administración."""

from datetime import UTC, datetime

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Gateway
from app.models.enums import Role
from app.schemas.gateway import TunnelCause, WireguardPeerReport
from app.services import gateway_tunnel
from app.services.gateway_tunnel import Peer
from tests.test_api_gateways import HEARTBEAT, _create, _enroll
from tests.test_gateway_vpn import conf

UP, DOWN = Peer(up=True, ping_ok=True), Peer(up=False, ping_ok=None)


def _gateway(**fields) -> Gateway:
    values = {
        "vpn_endpoint": "vdi.example.org:443", "wan_address": "172.16.4.37/24",
        "tunnel_dns_ok": True, "tunnel_endpoint_ip": "203.0.113.5", "tunnel_ping_ok": True,
        "tunnel_last_up_at": datetime(2030, 1, 1, tzinfo=UTC), "tunnel_last_up_wan": "172.16.4.37/24",
    }
    return Gateway(id="g1", name="hex-01", **{**values, **fields})


@pytest.mark.parametrize(
    ("fields", "others", "cause"),
    [
        ({"tunnel_dns_ok": False, "tunnel_endpoint_ip": None}, [UP], TunnelCause.DNS),
        ({}, [DOWN, DOWN], TunnelCause.ISARD_VPN),
        ({"tunnel_ping_ok": False}, [UP], TunnelCause.UNREACHABLE),
        ({"wan_address": "192.168.1.20/24"}, [UP], TunnelCause.NETWORK_CHANGED),
        ({}, [UP], TunnelCause.PORT_BLOCKED),
        ({"tunnel_last_up_at": None, "tunnel_last_up_wan": None}, [], TunnelCause.NEVER_CONNECTED),
        ({}, [], TunnelCause.LOST),
        # Sin respuesta al ping, pero a nadie le responde: IsardVDI no contesta al ping.
        ({"tunnel_ping_ok": False}, [Peer(up=True, ping_ok=False)], TunnelCause.LOST),
        # Agente antiguo: sin datos del endpoint.
        ({"tunnel_dns_ok": None, "tunnel_endpoint_ip": None, "tunnel_ping_ok": None}, [UP], TunnelCause.LOST),
    ],
)
def test_probable_cause(fields: dict, others: list[Peer], cause: TunnelCause) -> None:
    diagnosis = gateway_tunnel.diagnose(_gateway(**fields), others)
    assert diagnosis.cause is cause
    assert (diagnosis.others_up, diagnosis.others_down) == (
        sum(p.up for p in others), sum(not p.up for p in others),
    )


def test_records_what_the_agent_checked() -> None:
    gateway = _gateway()
    gateway_tunnel.record(gateway, [WireguardPeerReport(endpoint="vdi.example.org", resolved="", ping=False)])
    assert (gateway.tunnel_dns_ok, gateway.tunnel_endpoint_ip, gateway.tunnel_ping_ok) == (False, None, None)

    gateway_tunnel.record(gateway, [WireguardPeerReport(endpoint="vdi.example.org", resolved="203.0.113.5", ping=True)])
    assert (gateway.tunnel_dns_ok, gateway.tunnel_endpoint_ip, gateway.tunnel_ping_ok) == (True, "203.0.113.5", True)

    # Un agente antiguo no lo comprueba.
    gateway_tunnel.record(gateway, [WireguardPeerReport(last_handshake=30)])
    assert (gateway.tunnel_dns_ok, gateway.tunnel_endpoint_ip, gateway.tunnel_ping_ok) == (None, None, None)


# ── Por la API ────────────────────────────────────────────────────────────────


@pytest.fixture()
def admin(client: TestClient, make_user, auth_headers, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    return auth_headers(make_user(email="admin@x.local", role=Role.ADMIN))


def _connected(client: TestClient, admin: dict, name: str, address: str):
    """Un gateway con su Remote VPN; devuelve su id y una función que envía su heartbeat."""
    created = _create(client, admin, name=name)
    secret = _enroll(client, created["command"])
    gateway_id = created["gateway"]["id"]
    response = client.put(f"/gateways/{gateway_id}/isard/vpn", json={"conf": conf(address)}, headers=admin)
    assert response.status_code == 200, response.text

    def beat(handshake: int | None, wan: str = "172.16.4.37/24", resolved: str = "203.0.113.5", ping: bool = True):
        peer = {"interface": "remaket-isard", "last-handshake": handshake,
                "endpoint": "vdi.example.org", "resolved": resolved, "ping": ping}
        body = {**HEARTBEAT, "agent-version": 2, "wan-address": wan, "wireguard": [peer]}
        response = client.post("/gateways/heartbeat", json=body, headers={"Authorization": f"Bearer {secret}"})
        assert response.status_code == 200, response.text

    return gateway_id, beat


def _diagnosis(client: TestClient, admin: dict, gateway_id: str) -> dict | None:
    gateways = {g["id"]: g for g in client.get("/gateways", headers=admin).json()}
    return gateways[gateway_id]["tunnel_diagnosis"]


def test_diagnosis_compares_with_the_other_gateways(client: TestClient, admin: dict) -> None:
    first, beat_first = _connected(client, admin, "hex-01", "10.0.0.9")
    second, beat_second = _connected(client, admin, "hex-02", "10.0.0.10")

    beat_first(0)
    assert _diagnosis(client, admin, first) is None

    # Nunca ha conectado, pero el otro sí y este llega al endpoint: no le dejan pasar el puerto.
    beat_second(None)
    diagnosis = _diagnosis(client, admin, second)
    assert diagnosis["cause"] == "PORT_BLOCKED"
    assert diagnosis | {"last_up_at": None} == {
        "cause": "PORT_BLOCKED", "endpoint": "vdi.example.org:443", "dns_ok": True,
        "endpoint_ip": "203.0.113.5", "ping_ok": True, "last_up_at": None, "last_up_wan": None,
        "others_up": 1, "others_down": 0, "others_ping_ok": True,
    }
    beat_second(None, ping=False)
    assert _diagnosis(client, admin, second)["cause"] == "UNREACHABLE"
    beat_second(None, resolved="")
    assert _diagnosis(client, admin, second)["cause"] == "DNS"

    # Ninguno conecta: apunta a IsardVDI.
    beat_first(600)
    assert _diagnosis(client, admin, first)["cause"] == "ISARD_VPN"


def test_diagnosis_remembers_where_the_tunnel_worked(
    client: TestClient, admin: dict, db_session: Session
) -> None:
    gateway_id, beat = _connected(client, admin, "hex-01", "10.0.0.9")
    beat(0)
    beat(600, wan="192.168.1.20/24")
    diagnosis = _diagnosis(client, admin, gateway_id)
    assert (diagnosis["cause"], diagnosis["last_up_wan"]) == ("NETWORK_CHANGED", "172.16.4.37/24")
    assert diagnosis["last_up_at"] is not None

    # Vuelve a su red: funcionaba y ha dejado de hacerlo.
    beat(600)
    assert _diagnosis(client, admin, gateway_id)["cause"] == "LOST"

    # Una Remote VPN nueva empieza de cero: el handshake del peer anterior no cuenta.
    client.put(f"/gateways/{gateway_id}/isard/vpn", json={"conf": conf("10.0.0.11")}, headers=admin)
    beat(1)
    row = db_session.get(Gateway, gateway_id)
    db_session.refresh(row)
    assert (row.tunnel_last_up_at, row.tunnel_last_up_wan) == (None, None)
    beat(600)
    assert _diagnosis(client, admin, gateway_id)["cause"] == "NEVER_CONNECTED"
