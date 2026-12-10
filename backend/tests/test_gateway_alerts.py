"""Avisos por correo de los gateways (gateway-monitor-worker)."""

from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Gateway, GatewayBackup
from app.models.enums import Role
from app.services import gateway_alerts, gateway_config, gateway_service, notifications
from tests.test_api_gateways import HEARTBEAT, _create, _enroll
from tests.test_gateway_vpn import conf


@pytest.fixture()
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []
    monkeypatch.setattr(notifications, "send_gateway_alert_email", lambda **kw: calls.append(kw))
    return calls


@pytest.fixture()
def setup(client: TestClient, make_center, make_user, make_slot, auth_headers, db_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    center, other = make_center(), make_center(name="Otro", code="OTRO")
    admin = make_user(email="admin@x.local", role=Role.ADMIN)
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    make_user(email="ajeno@x.local", role=Role.TEACHER, training_center_id=other.id)
    mockup, _ = make_slot(training_center_id=center.id, created_by_id=teacher.id, name="PLC")
    created = _create(client, auth_headers(admin), training_center_id=center.id)
    secret = _enroll(client, created["command"])
    gateway_id = created["gateway"]["id"]
    client.put(f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": mockup.id}, headers=auth_headers(teacher))

    def beat(**extra) -> None:
        response = client.post("/gateways/heartbeat", json={**HEARTBEAT, **extra},
                               headers={"Authorization": f"Bearer {secret}"})
        assert response.status_code == 200, response.text

    def gateway() -> Gateway:
        db_session.expire_all()
        return db_session.get(Gateway, gateway_id)

    return {"admin": auth_headers(admin), "beat": beat, "gateway": gateway, "id": gateway_id}


def _silence(db: Session, gateway: Gateway, minutes: int = 10) -> None:
    gateway.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    db.commit()


def _kinds(sent: list[dict]) -> list[tuple[str, str]]:
    return [(c["kind"], c["to"]) for c in sent]


def test_an_outage_is_notified_once_and_its_recovery_too(
    setup: dict, sent: list[dict], db_session: Session
) -> None:
    setup["beat"]()
    _silence(db_session, setup["gateway"]())

    gateway_alerts.check_all(db_session)
    assert sorted(_kinds(sent)) == [("offline", "admin@x.local"), ("offline", "t@x.local")]
    # No se repite.
    gateway_alerts.check_all(db_session)
    assert len(sent) == 2

    setup["beat"]()
    gateway_alerts.check_all(db_session)
    assert sorted(_kinds(sent)[2:]) == [("online", "admin@x.local"), ("online", "t@x.local")]
    assert setup["gateway"]().alert_offline_since is None


def test_teachers_get_advice_and_admins_the_detail(setup: dict, sent: list[dict], db_session: Session) -> None:
    setup["beat"]()
    _silence(db_session, setup["gateway"]())
    gateway_alerts.check_all(db_session)
    by_user = {c["to"]: c for c in sent}
    assert by_user["t@x.local"]["advice"] is True and by_user["t@x.local"]["detail"] is None
    assert by_user["t@x.local"]["url"].endswith("/es/teacher/gateways")
    assert by_user["admin@x.local"]["advice"] is False and by_user["admin@x.local"]["detail"]
    assert by_user["admin@x.local"]["mockup_name"] == "PLC"
    assert "ajeno@x.local" not in by_user


def test_outages_are_notified_even_without_reservations(
    setup: dict, sent: list[dict], db_session: Session
) -> None:
    # Los gateways están siempre encendidos: cualquier caída es una incidencia.
    setup["beat"]()
    _silence(db_session, setup["gateway"]())
    gateway_alerts.check_all(db_session)
    assert sorted(_kinds(sent)) == [("offline", "admin@x.local"), ("offline", "t@x.local")]


def test_a_short_silence_is_not_an_outage(setup: dict, sent: list[dict], db_session: Session) -> None:
    # Menos de tres heartbeats sin llegar: aún no está desconectado.
    setup["beat"]()
    _silence(db_session, setup["gateway"](), minutes=2)
    gateway_alerts.check_all(db_session)
    assert sent == []


def test_tunnel_down_and_back(setup: dict, sent: list[dict], db_session: Session, client: TestClient) -> None:
    client.put(f"/gateways/{setup['id']}/isard/vpn", json={"conf": conf()}, headers=setup["admin"])
    stale = [{"interface": "remaket-isard", "last-handshake": 600}]
    setup["beat"](wireguard=stale)
    gateway_alerts.check_all(db_session)
    assert sorted(_kinds(sent)) == [("tunnel_down", "admin@x.local"), ("tunnel_down", "t@x.local")]

    setup["beat"](wireguard=[{"interface": "remaket-isard", "last-handshake": 20}])
    gateway_alerts.check_all(db_session)
    assert sorted(k for k in _kinds(sent) if k[0] == "tunnel_up") == [
        ("tunnel_up", "admin@x.local"), ("tunnel_up", "t@x.local"),
    ]


def test_losing_every_peer_is_a_tunnel_outage(
    setup: dict, sent: list[dict], db_session: Session, client: TestClient
) -> None:
    client.put(f"/gateways/{setup['id']}/isard/vpn", json={"conf": conf()}, headers=setup["admin"])
    # Con la configuración sin aplicar aún no hay túnel que perder.
    setup["beat"](wireguard=[])
    gateway_alerts.check_all(db_session)
    assert sent == []
    setup["beat"](wireguard=[], config=gateway_config.desired_version(setup["gateway"](), gateway_service.api_url()))
    setup["gateway"]().config_applied_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()
    gateway_alerts.check_all(db_session)
    assert sorted(_kinds(sent)) == [("tunnel_down", "admin@x.local"), ("tunnel_down", "t@x.local")]


def test_the_monitor_does_not_load_the_exports(setup: dict, sent: list[dict], db_session: Session) -> None:
    setup["beat"]()
    db_session.add(GatewayBackup(gateway_id=setup["id"], created_at=datetime.now(timezone.utc), digest="d",
                                 content="x", manual_change=True, changed_sections=["/ip address"]))
    db_session.commit()
    db_session.expunge_all()
    statements: list[str] = []

    def record(conn, cursor, statement, *args) -> None:
        statements.append(statement)

    event.listen(db_session.get_bind(), "before_cursor_execute", record)
    gateway_alerts.check_all(db_session)
    event.remove(db_session.get_bind(), "before_cursor_execute", record)
    assert _kinds(sent) == [("manual_change", "admin@x.local")]
    assert any("gateway_backups" in s for s in statements)
    assert not any("gateway_backups.content" in s for s in statements)


def test_tunnel_has_a_grace_period_after_applying_a_config(
    setup: dict, sent: list[dict], db_session: Session, client: TestClient
) -> None:
    client.put(f"/gateways/{setup['id']}/isard/vpn", json={"conf": conf()}, headers=setup["admin"])
    setup["beat"](wireguard=[{"interface": "remaket-isard", "last-handshake": None}])
    gateway = setup["gateway"]()
    gateway.config_applied_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    gateway_alerts.check_all(db_session)
    assert sent == []


def test_failed_config_goes_to_admins_once(setup: dict, sent: list[dict], db_session: Session) -> None:
    setup["beat"]()
    version = gateway_config.desired_version(setup["gateway"](), gateway_service.api_url())
    setup["beat"](**{"config-error": f"{version}: error al importarla"})
    gateway_alerts.check_all(db_session)
    gateway_alerts.check_all(db_session)
    assert _kinds(sent) == [("config_failed", "admin@x.local")]
    assert sent[0]["detail"] == f"{version}: error al importarla"


@pytest.mark.parametrize("locale", ["ES", "EU", "EN"])
@pytest.mark.parametrize("kind", ["offline", "online", "tunnel_down", "tunnel_up", "config_failed", "manual_change"])
def test_alert_emails_render_in_every_language(_silence_email: list[dict], kind: str, locale: str) -> None:
    # La función real: el conftest sustituye las send_* de email_service por un
    # registrador, pero notifications conserva la original (solo send_email
    # queda sustituida, que es lo que se captura aquí).
    notifications.send_gateway_alert_email(
        to="t@x.local", name="<b>Ane</b>", kind=kind, gateway_name="hex-01", mockup_name="PLC <S7>",
        since=datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc), url="https://remaket.example/es/teacher/gateways",
        detail="detalle <técnico>", advice=True, locale=locale,
    )
    [mail] = [m for m in _silence_email if "subject" in m]
    assert "{" not in mail["subject"]
    assert "&lt;b&gt;Ane" in mail["body"] and "<b>Ane" not in mail["body"]
    assert "PLC &lt;S7&gt;" in mail["body"] and "<S7>" not in mail["body"]
    assert "detalle &lt;técnico&gt;" in mail["body"]
    assert "https://remaket.example/es/teacher/gateways" in mail["body"]
