"""Copias de seguridad del servidor: registro, estado y avisos.

Las copias las hace scripts/backup.sh fuera de la aplicación y, al terminar
cada una, las registra con `python -m app.cli.backup_report` en el contenedor
de la API. Aquí se hace lo mismo que el script (el comando, con el JSON por la
entrada estándar) y se comprueba lo que ve la administración por HTTP y el
correo que recibe.

El comando de Docker Compose del stack es el de `make up`; con otro proyecto,
COMPOSE_PROJECT (como en el Makefile) o INTEGRATION_COMPOSE.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from conftest import Mailbox, World, expect, unique

REPO = Path(__file__).resolve().parents[2]
COMPOSE = shlex.split(
    os.environ.get(
        "INTEGRATION_COMPOSE",
        f"docker compose -p {os.environ.get('COMPOSE_PROJECT', 'remaket-dev')} "
        "-f docker-compose.yml -f compose.dev.yml",
    )
)


def record(host: str, *, ok: bool, error: str | None = None) -> None:
    """Registra una copia como lo hace scripts/backup.sh."""
    finished = datetime.now(timezone.utc)
    report = {
        "started_at": (finished - timedelta(minutes=3)).isoformat(),
        "finished_at": finished.isoformat(),
        "succeeded": ok,
        "host": host,
        "repository": "s3:https://usuario:secreto@s3.example.org/remaket-backups",
        "keep_daily": 7,
        "keep_weekly": 4,
        "keep_monthly": 6,
        **({"snapshot_id": "0123456789abcdef", "total_bytes": 2048, "added_bytes": 10, "snapshot_count": 3}
           if ok else {"error": error}),
    }
    result = subprocess.run(
        [*COMPOSE, "exec", "-T", "api", "python", "-m", "app.cli.backup_report"],
        input=json.dumps(report),
        text=True,
        capture_output=True,
        cwd=REPO,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_a_failed_backup_is_shown_and_mailed_to_admins(world: World, mailbox: Mailbox) -> None:
    admin = world.user("ADMIN", None)
    host = f"{unique('servidor')}.example.org"

    record(host, ok=False, error="Fatal: unable to open repository")

    status = expect(admin.api.get("/backups"), 200)
    run = next(r for r in status["runs"] if r["host"] == host)
    assert run["succeeded"] is False
    assert run["error"] == "Fatal: unable to open repository"
    assert run["repository"] == "s3:https://s3.example.org/remaket-backups"  # sin credenciales

    [mail] = [m for m in mailbox.wait_for(admin.email) if host in m.html]
    assert mail.subject == "Remaket — Ha fallado la copia de seguridad del servidor"
    assert "Fatal: unable to open repository" in mail.html
    assert "/es/admin/backups" in mail.html


def test_the_first_success_after_a_failure_is_mailed_too(world: World, mailbox: Mailbox) -> None:
    admin = world.user("ADMIN", None)
    host = f"{unique('servidor')}.example.org"

    record(host, ok=False, error="Fatal: wrong password or no key found")
    record(host, ok=True)

    status = expect(admin.api.get("/backups"), 200)
    assert status["last_success"]["host"] == host
    subjects = [m.subject for m in mailbox.wait_for(admin.email, count=2) if host in m.html]
    assert "Remaket — Las copias de seguridad del servidor vuelven a funcionar" in subjects


def test_only_admins_see_the_backups(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    expect(teacher.api.get("/backups"), 403)
    expect(student.api.get("/backups"), 403)
