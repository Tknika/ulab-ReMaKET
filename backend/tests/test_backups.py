"""Copias de seguridad del servidor: registro, avisos y estado (solo lectura).

Las copias las hace ``scripts/backup.sh`` fuera de la aplicación; ReMaKET solo
registra su resultado (``app.cli.backup_report``), lo enseña a la
administración y la avisa por correo de los fallos.
"""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events
from app.cli import backup_report
from app.models import BackupRun
from app.models.enums import Language, Role
from app.schemas.backup import BackupRunReport
from app.services import backup_service, notifications

T0 = datetime(2026, 12, 10, 3, 30, tzinfo=timezone.utc)


def _report(day: int = 0, *, ok: bool = True, **extra) -> BackupRunReport:
    started = T0 + timedelta(days=day)
    data = {
        "started_at": started,
        "finished_at": started + timedelta(minutes=4),
        "succeeded": ok,
        "host": "remaket.example.org",
        "repository": "s3:https://s3.example.org/remaket-backups",
        **(
            {"snapshot_id": f"snap{day}", "total_bytes": 10_000, "added_bytes": 120, "snapshot_count": day + 1,
             "keep_daily": 7, "keep_weekly": 4, "keep_monthly": 6}
            if ok
            else {"error": "Fatal: unable to open repository"}
        ),
    }
    return BackupRunReport(**{**data, **extra})


@pytest.fixture()
def alerts(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    sent: list[dict] = []
    monkeypatch.setattr(notifications, "send_backup_alert_email", lambda **kw: sent.append(kw))
    return sent


@pytest.fixture()
def admins(make_user):
    return [
        make_user(email="admin1@remaket.local", role=Role.ADMIN),
        make_user(email="admin2@remaket.local", role=Role.ADMIN, locale=Language.EU),
        make_user(email="baja@remaket.local", role=Role.ADMIN, is_active=False),
    ]


# ── Registro ──────────────────────────────────────────────────────────────────


def test_a_successful_backup_is_recorded_without_mail(db_session: Session, admins, alerts) -> None:
    run = backup_service.record_run(db_session, _report())

    stored = db_session.get(BackupRun, run.id)
    assert stored.succeeded and stored.snapshot_id == "snap0" and stored.keep_daily == 7
    assert stored.version  # la versión desplegada, la de la API
    assert alerts == []


def test_a_failed_backup_mails_the_active_admins(db_session: Session, admins, alerts) -> None:
    backup_service.record_run(db_session, _report(0))
    backup_service.record_run(db_session, _report(1, ok=False))

    assert sorted(a["to"] for a in alerts) == ["admin1@remaket.local", "admin2@remaket.local"]
    alert = next(a for a in alerts if a["to"] == "admin2@remaket.local")
    assert alert["kind"] == "failed"
    assert alert["error"] == "Fatal: unable to open repository"
    assert alert["last_success_at"] == T0 + timedelta(minutes=4)
    assert alert["url"].endswith("/eu/admin/backups")


def test_every_failure_mails_and_the_first_success_after_them_too(db_session: Session, admins, alerts) -> None:
    backup_service.record_run(db_session, _report(0, ok=False))
    backup_service.record_run(db_session, _report(1, ok=False))
    backup_service.record_run(db_session, _report(2))
    backup_service.record_run(db_session, _report(3))

    assert [a["kind"] for a in alerts if a["to"] == "admin1@remaket.local"] == ["failed", "failed", "recovered"]


def test_repository_credentials_are_never_stored(db_session: Session, alerts) -> None:
    run = backup_service.record_run(
        db_session, _report(repository="rest:https://usuario:secreto@backup.example.org:8000/remaket")
    )
    assert run.repository == "rest:https://backup.example.org:8000/remaket"


def test_long_errors_keep_their_end(db_session: Session, alerts) -> None:
    run = backup_service.record_run(db_session, _report(ok=False, error="x" * 10_000 + "causa"))
    assert len(run.error) == backup_service.ERROR_MAX
    assert run.error.endswith("causa")


def test_only_the_latest_runs_are_kept(db_session: Session, alerts, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backup_service, "RUNS_KEEP", 3)
    for day in range(5):
        backup_service.record_run(db_session, _report(day))

    kept = db_session.scalars(select(BackupRun.snapshot_id).order_by(BackupRun.finished_at)).all()
    assert kept == ["snap2", "snap3", "snap4"]


def test_a_backup_tells_the_admins_screens(db_session: Session, alerts, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[dict, set[str]]] = []
    monkeypatch.setattr(events, "_publish", lambda _s, message, audience: sent.append((message, audience)))

    backup_service.record_run(db_session, _report())

    assert sent == [({"type": "backups.changed"}, {events.ADMINS})]


# ── Comando que usa scripts/backup.sh ─────────────────────────────────────────


def test_the_command_records_the_json_it_receives(db_session: Session, alerts, monkeypatch) -> None:
    monkeypatch.setattr(backup_report, "SessionLocal", lambda: nullcontext(db_session))

    assert backup_report.main(_report().model_dump_json()) == 0
    assert db_session.scalar(select(func.count()).select_from(BackupRun)) == 1


@pytest.mark.parametrize("raw", ["", "{}", '{"started_at": "ayer"}', '{"succeeded": true, "otro": 1}'])
def test_the_command_rejects_invalid_reports(db_session: Session, raw: str, monkeypatch) -> None:
    monkeypatch.setattr(backup_report, "SessionLocal", lambda: nullcontext(db_session))

    assert backup_report.main(raw) == 1
    assert db_session.scalar(select(func.count()).select_from(BackupRun)) == 0


# ── Estado (GET /backups) ─────────────────────────────────────────────────────


def test_admins_see_the_status_with_the_last_success(
    client: TestClient, db_session: Session, admins, auth_headers, alerts
) -> None:
    backup_service.record_run(db_session, _report(0))
    backup_service.record_run(db_session, _report(1, ok=False))

    response = client.get("/backups", headers=auth_headers(admins[0]))

    assert response.status_code == 200
    body = response.json()
    assert body["max_age_hours"] == 26
    assert body["last_success"]["snapshot_id"] == "snap0"
    assert [r["succeeded"] for r in body["runs"]] == [False, True]


def test_without_backups_the_status_is_empty(client: TestClient, admins, auth_headers) -> None:
    body = client.get("/backups", headers=auth_headers(admins[0])).json()
    assert body["last_success"] is None and body["runs"] == []


@pytest.mark.parametrize("role", [Role.TEACHER, Role.STUDENT])
def test_only_admins_see_the_backups(client: TestClient, make_user, make_center, auth_headers, role) -> None:
    center = make_center()
    user = make_user(email=f"{role.value.lower()}@remaket.local", role=role, training_center_id=center.id)
    assert client.get("/backups", headers=auth_headers(user)).status_code == 403
    assert client.get("/backups").status_code == 401


# ── Correo ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("locale", ["ES", "EU", "EN"])
@pytest.mark.parametrize("kind", ["failed", "recovered"])
def test_backup_emails_render_in_every_language(_silence_email: list[dict], kind: str, locale: str) -> None:
    # La función real: notifications conserva la original (el conftest solo
    # deja sustituida send_email, que es lo que se captura aquí).
    notifications.send_backup_alert_email(
        to="a@x.local", name="<b>Ane</b>", kind=kind, host="remaket.example.org",
        started_at=T0, finished_at=T0, last_success_at=None, url="https://remaket.example/es/admin/backups",
        error="<script>alert(1)</script>", locale=locale,
    )
    [mail] = [m for m in _silence_email if "subject" in m]
    assert "{" not in mail["subject"]
    assert "&lt;b&gt;Ane" in mail["body"] and "<b>Ane" not in mail["body"]
    assert "<script>" not in mail["body"]
    assert ("&lt;script&gt;" in mail["body"]) == (kind == "failed")
    assert "https://remaket.example/es/admin/backups" in mail["body"]
