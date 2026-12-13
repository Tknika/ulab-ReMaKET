"""Copias de la configuración de los gateways (su /export) y cambios manuales."""

from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.integrations import routeros
from app.integrations.routeros import export
from app.models import Gateway, GatewayBackup
from app.models.enums import Role
from app.services import gateway_alerts, notifications
from tests.test_api_gateways import HEARTBEAT, _beat, _create, _enroll

EXPORT = """# 2030-01-01 10:00:00 by RouterOS 7.25.2
# software id = ABCD-1234
#
/interface bridge
add comment=defconf name=bridge
/ip address
add address=192.168.0.254/24 comment=remaket interface=bridge network=\\
    192.168.0.0
/system scheduler
add interval=1m name=remaket-heartbeat on-event=\\
    "/system script run remaket-heartbeat" policy=read,write start-time=startup
/system script
add dont-require-permissions=no name=remaket-secret owner=admin policy=read \\
    source={secret}
add dont-require-permissions=no name=remaket-heartbeat owner=admin policy=\\
    read,write source=":local api \\"https://x/api\\"\\r\\
    \\n:log info \\"hola\\""
add dont-require-permissions=no name=propio owner=admin policy=read source=":log info propio"
/interface bridge port
add bridge=bridge comment=defconf interface=ether2
"""


# ── El export ─────────────────────────────────────────────────────────────────


def test_clean_drops_remaket_scripts_and_the_secret() -> None:
    text = EXPORT.format(secret="s3cr3t-del-gateway")
    cleaned = export.clean(text, "s3cr3t-del-gateway")
    assert "s3cr3t" not in cleaned
    assert "remaket-heartbeat" not in cleaned and "remaket-secret" not in cleaned
    # Lo demás se conserva tal cual, también las entradas en varias líneas.
    assert "add address=192.168.0.254/24 comment=remaket interface=bridge network=\\\n    192.168.0.0" in cleaned
    assert 'name=propio owner=admin policy=read source=":log info propio"' in cleaned
    # La sección que solo tenía lo de ReMaKET desaparece.
    assert "/system scheduler" not in cleaned
    assert cleaned.startswith("# 2030-01-01 10:00:00 by RouterOS 7.25.2\n")
    assert cleaned.rstrip().endswith("add bridge=bridge comment=defconf interface=ether2")


def test_clean_only_drops_the_entries_named_remaket() -> None:
    text = (
        "/system script\n"
        'add name=local-check owner=admin source="/system script run '
        '\\[find name=remaket-heartbeat]; :put \\" name=remaket-x\\""\n'
        'add name="remaket-secret" owner=admin source=abc\n'
        "add owner=admin policy=read name=remaket-\\\n    applied source=\"v1\"\n"
    )
    cleaned = export.clean(text)
    assert "name=local-check" in cleaned
    assert "remaket-secret" not in cleaned and "v1" not in cleaned


def test_the_digest_ignores_the_header_and_spots_changes() -> None:
    a = export.clean(EXPORT.format(secret="x"))
    later = a.replace("# 2030-01-01 10:00:00", "# 2030-01-02 11:00:00")
    assert export.digest(a) == export.digest(later)
    changed = a.replace("192.168.0.254/24", "192.168.0.1/24")
    assert export.digest(a) != export.digest(changed)
    assert export.changed_sections(a, changed) == ["/ip address"]
    added = a + "/ip firewall filter\nadd action=accept chain=input\n"
    assert export.changed_sections(a, added) == ["/ip firewall filter"]
    # Lo que RouterOS añade por su cuenta no cuenta.
    noise = a + "/system keymat-provider\nadd disabled=yes name=default type=qkd\n"
    assert export.digest(a) != export.digest(noise)
    assert export.changed_sections(a, noise) == []


# ── Con la API ────────────────────────────────────────────────────────────────


@pytest.fixture()
def gw(client: TestClient, make_center, make_user, auth_headers, monkeypatch: pytest.MonkeyPatch) -> dict:
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    center = make_center()
    admin = make_user(email="admin@x.local", role=Role.ADMIN, first_name="Ane", last_name="Admin")
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    created = _create(client, auth_headers(admin), training_center_id=center.id)
    secret = _enroll(client, created["command"])
    return {
        "id": created["gateway"]["id"],
        "secret": secret,
        "admin": auth_headers(admin),
        "teacher": auth_headers(teacher),
    }


def _send(client: TestClient, gw: dict, text: str) -> None:
    response = client.post(
        "/gateways/backup",
        json={"export": text},
        headers={"Authorization": f"Bearer {gw['secret']}"},
    )
    assert response.status_code == 204, response.text


def _backups(client: TestClient, gw: dict) -> list[dict]:
    response = client.get(f"/gateways/{gw['id']}/backups", headers=gw["admin"])
    assert response.status_code == 200, response.text
    return response.json()


def _shift(db: Session, gw: dict, minutes: int) -> None:
    """Hace como si la última copia y su petición fueran de hace ``minutes``."""
    gateway = db.get(Gateway, gw["id"])
    for field in ("backup_checked_at", "backup_requested_at", "config_applied_at"):
        value = getattr(gateway, field)
        if value is not None:
            setattr(gateway, field, value - timedelta(minutes=minutes))
    for backup in gateway.backups:
        backup.created_at -= timedelta(minutes=minutes)
    db.commit()


def test_remaket_asks_for_a_backup_periodically(client: TestClient, gw: dict, db_session: Session) -> None:
    assert _beat(client, gw["secret"]).json()["action"] == "backup"
    # Pedida: no se repite en cada heartbeat mientras no llegue.
    assert _beat(client, gw["secret"]).json()["action"] is None
    _send(client, gw, EXPORT.format(secret=gw["secret"]))
    assert _beat(client, gw["secret"]).json()["action"] is None

    _shift(db_session, gw, settings.gateway_backup_minutes)
    assert _beat(client, gw["secret"]).json()["action"] == "backup"


def test_applying_a_config_triggers_a_backup(client: TestClient, gw: dict, db_session: Session) -> None:
    wanted = _beat(client, gw["secret"]).json()["config"]
    _send(client, gw, EXPORT.format(secret=gw["secret"]))
    _shift(db_session, gw, 15)
    client.post(
        "/gateways/config/applied", json={"config": wanted}, headers={"Authorization": f"Bearer {gw['secret']}"}
    )
    # El agente informa de la versión que tiene aplicada.
    assert _beat(client, gw["secret"], {**HEARTBEAT, "config": wanted}).json()["action"] == "backup"


def test_backups_are_kept_only_when_the_config_changes(client: TestClient, gw: dict) -> None:
    _beat(client, gw["secret"])
    text = EXPORT.format(secret=gw["secret"])
    _send(client, gw, text)
    _send(client, gw, text.replace("10:00:00", "11:00:00"))
    [only] = _backups(client, gw)
    assert only["manual_change"] is False and only["changed_sections"] is None
    assert only["routeros_version"] == "7.25.2"

    download = client.get(f"/gateways/{gw['id']}/backups/{only['id']}", headers=gw["admin"])
    assert download.status_code == 200
    assert download.headers["content-disposition"].startswith('attachment; filename="hex-01-')
    assert download.headers["cache-control"] == "no-store"
    assert gw["secret"] not in download.text and "remaket-secret" not in download.text
    assert client.get(f"/gateways/{gw['id']}/backups/{only['id']}/diff", headers=gw["admin"]).text == ""


def test_a_change_without_remaket_is_a_manual_change(
    client: TestClient, gw: dict, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[dict] = []
    monkeypatch.setattr(notifications, "send_gateway_alert_email", lambda **kw: sent.append(kw))
    _beat(client, gw["secret"])
    text = EXPORT.format(secret=gw["secret"])
    _send(client, gw, text)
    _shift(db_session, gw, 60)
    _send(client, gw, text.replace("192.168.0.254/24", "192.168.0.1/24"))

    newest, first = _backups(client, gw)
    assert newest["manual_change"] is True and newest["changed_sections"] == ["/ip address"]
    assert first["manual_change"] is False
    diff = client.get(f"/gateways/{gw['id']}/backups/{newest['id']}/diff", headers=gw["admin"]).text
    assert "-add address=192.168.0.254/24" in diff and "+add address=192.168.0.1/24" in diff

    [item] = client.get("/gateways", headers=gw["admin"]).json()
    assert item["manual_change_at"] is not None and item["backup_checked_at"] is not None

    # Aviso solo a la administración, una vez.
    gateway_alerts.check_all(db_session)
    gateway_alerts.check_all(db_session)
    assert [(c["kind"], c["to"]) for c in sent] == [("manual_change", "admin@x.local")]
    assert sent[0]["detail"] == "Secciones: /ip address"

    reviewed = client.post(f"/gateways/{gw['id']}/backups/{newest['id']}/reviewed", headers=gw["admin"])
    assert reviewed.status_code == 200 and reviewed.json()["reviewed_by"] == "Ane Admin"
    [item] = client.get("/gateways", headers=gw["admin"]).json()
    assert item["manual_change_at"] is None


def test_changes_after_applying_a_config_or_upgrading_are_not_manual(
    client: TestClient, gw: dict, db_session: Session
) -> None:
    wanted = _beat(client, gw["secret"]).json()["config"]
    text = EXPORT.format(secret=gw["secret"])
    _send(client, gw, text)
    _shift(db_session, gw, 60)
    client.post(
        "/gateways/config/applied", json={"config": wanted}, headers={"Authorization": f"Bearer {gw['secret']}"}
    )
    _send(client, gw, text.replace("192.168.0.254/24", "192.168.0.1/24"))

    _shift(db_session, gw, 60)
    _beat(client, gw["secret"], {**HEARTBEAT, "version": "7.26"})
    _send(client, gw, text.replace("ether2", "ether3"))
    assert [b["manual_change"] for b in _backups(client, gw)] == [False, False, False]


def test_the_export_before_applying_a_config_separates_manual_changes(
    client: TestClient, gw: dict, db_session: Session
) -> None:
    # El agente envía su /export justo antes de aplicar una configuración nueva: lo
    # tocado a mano desde la última copia no se confunde con la configuración.
    wanted = _beat(client, gw["secret"]).json()["config"]
    text = EXPORT.format(secret=gw["secret"])
    _send(client, gw, text)
    _shift(db_session, gw, 60)
    by_hand = text.replace("ether2", "ether3")
    _send(client, gw, by_hand)  # antes de aplicar
    client.post(
        "/gateways/config/applied", json={"config": wanted}, headers={"Authorization": f"Bearer {gw['secret']}"}
    )
    _send(client, gw, by_hand.replace("192.168.0.254/24", "192.168.0.1/24"))  # después
    after, before, first = _backups(client, gw)
    assert (first["manual_change"], before["manual_change"], after["manual_change"]) == (False, True, False)
    assert before["changed_sections"] == ["/interface bridge port"]


def test_changes_routeros_makes_by_itself_are_not_manual(
    client: TestClient, gw: dict, db_session: Session
) -> None:
    _beat(client, gw["secret"])
    text = EXPORT.format(secret=gw["secret"])
    _send(client, gw, text)
    _shift(db_session, gw, 60)
    _send(client, gw, text + "/system keymat-provider\nadd disabled=yes name=default type=qkd\n")
    newest, _ = _backups(client, gw)
    assert newest["manual_change"] is False and newest["changed_sections"] == []


def test_only_the_latest_backups_are_kept(
    client: TestClient, gw: dict, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "gateway_backup_keep", 2)
    _beat(client, gw["secret"])
    for n in range(4):
        _send(client, gw, EXPORT.format(secret="x").replace("ether2", f"ether{n + 2}"))
        _shift(db_session, gw, 5)
    assert len(_backups(client, gw)) == 2
    assert db_session.query(GatewayBackup).count() == 2


def test_backups_are_for_admins_and_known_gateways(client: TestClient, gw: dict) -> None:
    assert client.get(f"/gateways/{gw['id']}/backups", headers=gw["teacher"]).status_code == 403
    response = client.post("/gateways/backup", json={"export": "x"}, headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401
    assert client.get(f"/gateways/{gw['id']}/backups/otra", headers=gw["admin"]).status_code == 404


def test_deleting_a_gateway_deletes_its_backups(client: TestClient, gw: dict, db_session: Session) -> None:
    _beat(client, gw["secret"])
    _send(client, gw, EXPORT.format(secret="x"))
    assert client.delete(f"/gateways/{gw['id']}", headers=gw["admin"]).status_code == 204
    assert db_session.query(GatewayBackup).count() == 0


def test_the_agent_sends_its_export() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api")
    assert '/export file=remaket-export' in agent
    # También justo antes y justo después de aplicar una configuración nueva.
    assert "$backup api=$api auth=$auth\n$put \"remaket-pending\"" in agent
    assert "aplicada\")\n  $backup api=$api auth=$auth\n" in agent
    assert '($api . "/gateways/backup")' in agent
    assert '"export"=$c' in agent

