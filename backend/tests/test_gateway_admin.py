"""Custodia de la contraseña del usuario admin de los gateways."""

import re

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import events
from app.config import settings
from app.models.enums import Role
from tests.test_api_gateways import HEARTBEAT, _create, _enroll


@pytest.fixture(autouse=True)
def secrets_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())


@pytest.fixture()
def admin_user(make_user):
    return make_user(email="admin@x.local", role=Role.ADMIN, first_name="Ane", last_name="Admin")


@pytest.fixture()
def admin(admin_user, auth_headers) -> dict:
    return auth_headers(admin_user)


@pytest.fixture()
def gateway(client: TestClient, admin: dict) -> dict:
    created = _create(client, admin)
    secret = _enroll(client, created["command"])
    return {"id": created["gateway"]["id"], "auth": {"Authorization": f"Bearer {secret}"}}


def _config(client: TestClient, gateway: dict) -> str:
    return client.get("/gateways/config", headers=gateway["auth"]).text


def _config_password(script: str) -> str:
    match = re.search(r'/user set \[find where name="admin"\] password="([A-Za-z0-9]+)"', script)
    assert match, script
    return match.group(1)


def _listed(client: TestClient, admin: dict) -> dict:
    [row] = client.get("/gateways", headers=admin).json()
    return row


def test_enrollment_generates_a_password_that_the_config_applies(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    row = _listed(client, admin)
    assert row["admin_password_custodied"] is True
    assert row["admin_password_set_at"] is not None
    password = _config_password(_config(client, gateway))
    assert len(password) == 24
    # Nunca aparece en el listado.
    assert password not in client.get("/gateways", headers=admin).text


def test_admins_reveal_it_and_the_query_is_recorded(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    response = client.post(f"/gateways/{gateway['id']}/admin-password", headers=admin)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["username"] == "admin"
    assert body["password"] == _config_password(_config(client, gateway))
    # La configuración aún no está aplicada: puede seguir con la anterior.
    assert body["applied"] is False

    row = _listed(client, admin)
    assert row["admin_password_revealed_by"] == "Ane Admin"
    assert row["admin_password_revealed_at"] is not None


def test_applied_flag_follows_the_config(client: TestClient, admin: dict, gateway: dict) -> None:
    wanted = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"]
    client.post("/gateways/config/applied", json={"config": wanted}, headers=gateway["auth"])
    # La confirmación no basta: si su respuesta se pierde, el gateway vuelve atrás.
    body = client.post(f"/gateways/{gateway['id']}/admin-password", headers=admin).json()
    assert body["applied"] is False
    assert _listed(client, admin)["admin_password_applied"] is False
    _report(client, gateway, wanted)
    body = client.post(f"/gateways/{gateway['id']}/admin-password", headers=admin).json()
    assert body["applied"] is True
    # La ficha lo ve en la lista, sin volver a consultar la contraseña.
    assert _listed(client, admin)["admin_password_applied"] is True


def test_applying_the_password_tells_the_admins(
    client: TestClient, admin: dict, gateway: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    wanted = _report(client, gateway, "")["config"]
    sent: list[dict] = []
    monkeypatch.setattr(events, "_publish", lambda _s, message, _audience: sent.append(message))
    _report(client, gateway, wanted)
    assert {"type": "gateway.changed", "gateway_id": gateway["id"]} in sent


def _report(client: TestClient, gateway: dict, config: str) -> dict:
    response = client.post("/gateways/heartbeat", json={**HEARTBEAT, "config": config}, headers=gateway["auth"])
    assert response.status_code == 200, response.text
    return response.json()


def test_the_previous_password_is_kept_until_the_gateway_has_the_new_one(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    url = f"/gateways/{gateway['id']}/admin-password"
    first = _report(client, gateway, "")["config"]
    # Sin confirmar la primera no se puede rotar: podría ser la única que funciona.
    assert client.post(f"{url}/rotate", headers=admin).status_code == 409
    _report(client, gateway, first)
    old = client.post(url, headers=admin).json()
    assert old["previous_password"] is None

    assert client.post(f"{url}/rotate", headers=admin).status_code == 200
    # Aplicada según el servidor, pero el gateway volvió atrás: sigue con la anterior.
    second = _report(client, gateway, first)["config"]
    client.post("/gateways/config/applied", json={"config": second}, headers=gateway["auth"])
    client.post("/gateways/heartbeat", json={**HEARTBEAT, "config": first, "config-error": f"{second}: x"},
                headers=gateway["auth"])
    shown = client.post(url, headers=admin).json()
    assert shown["applied"] is False and shown["previous_password"] == old["password"]
    assert client.post(f"{url}/rotate", headers=admin).status_code == 409

    _report(client, gateway, second)
    shown = client.post(url, headers=admin).json()
    assert shown["applied"] is True and shown["previous_password"] is None


def test_rotating_is_the_way_out_when_the_key_is_lost(
    client: TestClient, admin: dict, gateway: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    url = f"/gateways/{gateway['id']}/admin-password"
    assert client.post(f"{url}/rotate", headers=admin).status_code == 200
    assert client.post(url, headers=admin).json()["previous_password"] is None


def test_rotating_changes_the_password_and_the_config(
    client: TestClient, admin: dict, gateway: dict
) -> None:
    before_script = _config(client, gateway)
    before = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"]
    _report(client, gateway, before)
    rotated = client.post(f"/gateways/{gateway['id']}/admin-password/rotate", headers=admin)
    assert rotated.status_code == 200
    after = client.post("/gateways/heartbeat", json=HEARTBEAT, headers=gateway["auth"]).json()["config"]
    assert after != before
    assert _config_password(_config(client, gateway)) != _config_password(before_script)


def test_only_admins(client: TestClient, gateway: dict, make_center, make_user, auth_headers) -> None:
    center = make_center()
    teacher = auth_headers(make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id))
    assert client.post(f"/gateways/{gateway['id']}/admin-password", headers=teacher).status_code == 403
    assert client.post(f"/gateways/{gateway['id']}/admin-password/rotate", headers=teacher).status_code == 403


def test_without_key_the_password_is_generated_later(
    client: TestClient, admin: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "gateway_secrets_key", "")
    created = _create(client, admin)
    secret = _enroll(client, created["command"])
    assert _listed(client, admin)["admin_password_custodied"] is False
    assert client.post(f"/gateways/{created['gateway']['id']}/admin-password", headers=admin).status_code == 404

    # Con la clave ya configurada, el siguiente heartbeat la genera.
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    client.post("/gateways/heartbeat", json=HEARTBEAT, headers={"Authorization": f"Bearer {secret}"})
    assert _listed(client, admin)["admin_password_custodied"] is True
