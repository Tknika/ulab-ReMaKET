"""Configuración de los gateways: versión deseada, descarga, confirmación y fallos."""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import settings
from app.models.enums import Role
from tests.test_api_gateways import HEARTBEAT, _create, _enroll
from tests.test_gateway_vpn import PRIVATE, conf


@pytest.fixture(autouse=True)
def secrets_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())


@pytest.fixture()
def admin(make_user, auth_headers) -> dict:
    return auth_headers(make_user(email="admin@x.local", role=Role.ADMIN))


@pytest.fixture()
def gateway(client: TestClient, admin: dict) -> dict:
    """Gateway dado de alta: devuelve su id y las cabeceras con su secreto."""
    created = _create(client, admin)
    secret = _enroll(client, created["command"])
    return {"id": created["gateway"]["id"], "auth": {"Authorization": f"Bearer {secret}"}}


def _beat(client: TestClient, gateway: dict, **extra) -> dict:
    response = client.post("/gateways/heartbeat", json={**HEARTBEAT, **extra}, headers=gateway["auth"])
    assert response.status_code == 200, response.text
    return response.json()


def _listed(client: TestClient, admin: dict) -> dict:
    [row] = client.get("/gateways", headers=admin).json()
    return row


def test_the_gateway_downloads_its_config(client: TestClient, admin: dict, gateway: dict) -> None:
    wanted = _beat(client, gateway)["config"]
    response = client.get("/gateways/config", headers=gateway["auth"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    script = response.text
    # Sin Remote VPN: solo la LAN y el agente, sin túnel.
    assert 'address=192.168.88.1/24 interface="bridge"' in script
    assert "wireguard add" not in script
    assert _listed(client, admin)["config_state"] == "PENDING"
    assert len(wanted) == 16


def test_config_requires_the_gateway_secret(client: TestClient, gateway: dict) -> None:
    assert client.get("/gateways/config").status_code == 401
    assert client.get("/gateways/config", headers={"Authorization": "Bearer otro"}).status_code == 401
    applied = client.post("/gateways/config/applied", json={"config": "x"})
    assert applied.status_code == 401


def test_uploading_the_vpn_changes_the_config(client: TestClient, admin: dict, gateway: dict) -> None:
    before = _beat(client, gateway)["config"]
    client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    after = _beat(client, gateway)["config"]
    assert after != before

    script = client.get("/gateways/config", headers=gateway["auth"]).text
    assert f'private-key="{PRIVATE}"' in script
    assert "action=netmap to-addresses=192.168.88.0/24" in script
    # La administración nunca ve la clave privada.
    assert PRIVATE not in client.get("/gateways", headers=admin).text


def test_confirmed_config_is_applied(client: TestClient, admin: dict, gateway: dict) -> None:
    wanted = _beat(client, gateway)["config"]
    response = client.post("/gateways/config/applied", json={"config": wanted}, headers=gateway["auth"])
    assert response.status_code == 204
    row = _listed(client, admin)
    assert (row["config_state"], row["config_error"]) == ("APPLIED", None)
    assert row["config_applied_at"] is not None
    # El siguiente heartbeat, con esa versión, la mantiene aplicada.
    _beat(client, gateway, config=wanted)
    assert _listed(client, admin)["config_state"] == "APPLIED"


def test_a_failed_version_is_reported_and_cleared_by_the_next(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    wanted = _beat(client, gateway)["config"]
    _beat(client, gateway, **{"config-error": f"{wanted}: error al importarla"})
    row = _listed(client, admin)
    assert row["config_state"] == "FAILED"
    assert row["config_error"] == f"{wanted}: error al importarla"

    # Un cambio de configuración (otra versión) vuelve a estar pendiente…
    client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    newer = _beat(client, gateway)["config"]
    assert _listed(client, admin)["config_state"] == "PENDING"
    # …y al aplicarla se olvida el fallo anterior.
    client.post("/gateways/config/applied", json={"config": newer}, headers=gateway["auth"])
    assert _listed(client, admin)["config_error"] is None


def test_a_gateway_without_config_does_not_hide_a_failure(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    wanted = _beat(client, gateway)["config"]
    client.post("/gateways/config/applied", json={"config": wanted}, headers=gateway["auth"])
    assert _listed(client, admin)["config_state"] == "APPLIED"
    # Repetir el alta borra la configuración aplicada del gateway: informa de una vacía…
    _beat(client, gateway, config="")
    row = _listed(client, admin)
    assert (row["config_state"], row["config_applied_at"]) == ("PENDING", None)
    # …y si al aplicarla de nuevo falla, se ve (y se puede reintentar).
    _beat(client, gateway, config="", **{"config-error": f"{wanted}: error al importarla"})
    assert _listed(client, admin)["config_state"] == "FAILED"
    retry = client.post(f"/gateways/{gateway['id']}/action", json={"action": "retry-config"}, headers=admin)
    assert retry.status_code == 200


def test_without_the_secrets_key_the_config_is_unavailable(
    client: TestClient, admin: dict, gateway: dict, monkeypatch
) -> None:
    client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    monkeypatch.setattr(settings, "gateway_secrets_key", "")
    assert _beat(client, gateway)["config"] is None
    assert client.get("/gateways/config", headers=gateway["auth"]).status_code == 503
    assert _listed(client, admin)["config_state"] == "UNAVAILABLE"
