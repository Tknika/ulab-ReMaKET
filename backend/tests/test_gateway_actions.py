"""Acciones remotas de la administración: viajan en la respuesta del heartbeat."""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import settings
from app.integrations import routeros
from app.models.enums import Role
from tests.test_api_gateways import HEARTBEAT, _beat, _create, _enroll


@pytest.fixture()
def gw(client: TestClient, make_center, make_user, auth_headers, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    center = make_center()
    admin = make_user(email="admin@x.local", role=Role.ADMIN, first_name="Ane", last_name="Admin")
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    created = _create(client, auth_headers(admin), training_center_id=center.id)
    return {
        "id": created["gateway"]["id"],
        "command": created["command"],
        "admin": auth_headers(admin),
        "teacher": auth_headers(teacher),
    }


def _enrolled(client: TestClient, gw: dict) -> str:
    secret = _enroll(client, gw["command"])
    assert _beat(client, secret).status_code == 200
    return secret


def _act(client: TestClient, gw: dict, action: str):
    return client.post(f"/gateways/{gw['id']}/action", json={"action": action}, headers=gw["admin"])


def _gateway(client: TestClient, gw: dict) -> dict:
    [item] = client.get("/gateways", headers=gw["admin"]).json()
    return item


def test_an_action_is_delivered_once_in_the_next_heartbeat(client: TestClient, gw: dict) -> None:
    secret = _enrolled(client, gw)
    response = _act(client, gw, "reboot")
    assert response.status_code == 200, response.text
    assert response.json()["pending_action"] == "reboot"
    assert response.json()["pending_action_by"] == "Ane Admin"

    assert _beat(client, secret).json()["action"] == "reboot"
    # Una sola vez: si se pierde la respuesta, no se repite sola.
    assert _beat(client, secret).json()["action"] is None
    item = _gateway(client, gw)
    assert item["pending_action"] is None
    assert item["last_action"] == "reboot" and item["last_action_at"] is not None


def test_a_new_action_replaces_the_pending_one_and_can_be_cancelled(client: TestClient, gw: dict) -> None:
    secret = _enrolled(client, gw)
    _act(client, gw, "reboot")
    assert _act(client, gw, "send-log").json()["pending_action"] == "send-log"
    response = client.delete(f"/gateways/{gw['id']}/action", headers=gw["admin"])
    assert response.status_code == 200 and response.json()["pending_action"] is None
    assert _beat(client, secret).json()["action"] is None


def test_actions_need_an_enrolled_gateway_and_an_admin(client: TestClient, gw: dict) -> None:
    assert _act(client, gw, "reboot").status_code == 409
    _enrolled(client, gw)
    teacher = client.post(f"/gateways/{gw['id']}/action", json={"action": "reboot"}, headers=gw["teacher"])
    assert teacher.status_code == 403
    assert _act(client, gw, "format-disk").status_code == 422
    assert client.get(f"/gateways/{gw['id']}/log", headers=gw["teacher"]).status_code == 403


def test_retry_only_when_the_config_failed(client: TestClient, gw: dict) -> None:
    secret = _enrolled(client, gw)
    assert _act(client, gw, "retry-config").status_code == 409

    wanted = _beat(client, secret).json()["config"]
    _beat(client, secret, {**HEARTBEAT, "config-error": f"{wanted}: error al importarla"})
    assert _gateway(client, gw)["config_state"] == "FAILED"
    assert _act(client, gw, "retry-config").status_code == 200

    assert _beat(client, secret).json()["action"] == "retry-config"
    # Mientras lo reintenta, vuelve a estar pendiente.
    item = _gateway(client, gw)
    assert item["config_state"] == "PENDING" and item["config_error"] is None


def test_the_gateway_sends_its_log_without_its_secret(client: TestClient, gw: dict) -> None:
    secret = _enrolled(client, gw)
    _act(client, gw, "send-log")
    assert _beat(client, secret).json()["action"] == "send-log"

    lines = [
        {"time": "2026-11-29 16:21:20", "topics": ["script", "info"], "message": "remaket: configuracion aplicada"},
        {"time": "16:21:21", "topics": "system,info", "message": f"new script added (source={secret})"},
        {"time": "16:21:22", "topics": ["system", "info"], "message": "x" * 900},
    ]
    response = client.post("/gateways/log", json={"lines": lines}, headers={"Authorization": f"Bearer {secret}"})
    assert response.status_code == 204, response.text

    log = client.get(f"/gateways/{gw['id']}/log", headers=gw["admin"])
    assert log.status_code == 200 and log.headers["cache-control"] == "no-store"
    body = log.json()
    assert body["received_at"] is not None
    assert body["lines"][0] == lines[0]
    assert body["lines"][1]["topics"] == ["system", "info"]
    assert secret not in body["lines"][1]["message"] and "[secreto]" in body["lines"][1]["message"]
    assert len(body["lines"][2]["message"]) == 300
    assert _gateway(client, gw)["log_received_at"] is not None


def test_only_known_gateways_can_send_a_log(client: TestClient, gw: dict) -> None:
    response = client.post("/gateways/log", json={"lines": []}, headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_the_agent_runs_the_actions() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api")
    assert ':local act ($d->"action")' in agent
    assert "/system reboot" in agent
    assert '$del "remaket-failed"' in agent
    assert '($api . "/gateways/log")' in agent
    # Las líneas con el secreto no salen del gateway.
    assert "[:find $m $secret]" in agent
    enrollment = routeros.render_enrollment(api_url="https://x/api", secret="s" * 43, interval_seconds=60)
    assert "policy=read,write,test,policy,sensitive,reboot" in enrollment
