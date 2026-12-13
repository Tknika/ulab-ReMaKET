"""Registro y estado de las copias de seguridad del servidor.

ReMaKET no hace las copias ni conoce su repositorio: las hace el servidor
(``scripts/backup.sh``, desde un temporizador de systemd que instala el
playbook de Ansible) y, al terminar cada una, registra aquí su resultado con
``python -m app.cli.backup_report``. La aplicación solo lo enseña a la
administración y la avisa por correo cuando una copia falla (y cuando vuelven
a funcionar). Ver «Copias de seguridad» en ``docs/DESPLIEGUE.md``.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import BackupRun
from app.schemas.backup import BackupRunReport, BackupRunResponse, BackupStatusResponse
from app.services import notifications

#: Copias que se conservan en el registro (las más recientes).
RUNS_KEEP = 100
#: Copias que devuelve el estado.
RUNS_SHOWN = 20
#: Caracteres del error que se guardan (los últimos: ahí está la causa).
ERROR_MAX = 4000

_USERINFO = re.compile(r"(?<=://)[^/@]*@")


def strip_credentials(repository: str | None) -> str | None:
    """Quita el usuario y la contraseña de una URL de repositorio, si los lleva."""
    if repository is None:
        return None
    return _USERINFO.sub("", repository.strip()) or None


def record_run(db: Session, report: BackupRunReport) -> BackupRun:
    """Registra una copia, conserva las ``RUNS_KEEP`` últimas y avisa si toca."""
    previous = db.scalar(select(BackupRun).order_by(BackupRun.finished_at.desc()).limit(1))
    data = report.model_dump()
    data["repository"] = strip_credentials(report.repository)
    if report.error:
        data["error"] = report.error.strip()[-ERROR_MAX:] or None
    run = BackupRun(**data, version=settings.remaket_version)
    db.add(run)
    db.flush()

    old = db.scalars(
        select(BackupRun).order_by(BackupRun.finished_at.desc()).offset(RUNS_KEEP)
    ).all()
    for row in old:
        db.delete(row)
    db.commit()

    if not run.succeeded:
        notifications.notify_backup(db, "failed", run)
    elif previous is not None and not previous.succeeded:
        notifications.notify_backup(db, "recovered", run)
    return run


def status(db: Session) -> BackupStatusResponse:
    runs = db.scalars(
        select(BackupRun).order_by(BackupRun.finished_at.desc()).limit(RUNS_SHOWN)
    ).all()
    last_success = db.scalar(
        select(BackupRun)
        .where(BackupRun.succeeded.is_(True))
        .order_by(BackupRun.finished_at.desc())
        .limit(1)
    )
    return BackupStatusResponse(
        max_age_hours=settings.backup_max_age_hours,
        last_success=BackupRunResponse.model_validate(last_success) if last_success else None,
        runs=[BackupRunResponse.model_validate(r) for r in runs],
    )
