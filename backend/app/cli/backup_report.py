"""Registra en ReMaKET el resultado de una copia de seguridad del servidor.

Lo llama ``scripts/backup.sh`` al terminar cada copia, con el resultado en JSON
por la entrada estándar (ver ``BackupRunReport``)::

    echo '{"started_at": "…", "finished_at": "…", "succeeded": true, …}' \\
        | docker compose exec -T api python -m app.cli.backup_report

Guarda la copia (``backup_runs``) y, si ha fallado, avisa por correo a la
administración. Sale con 0 si la ha registrado y con 1 si no (JSON no válido o
base de datos inaccesible).
"""

import logging
import sys

from pydantic import ValidationError

from app.database import SessionLocal
from app.schemas.backup import BackupRunReport
from app.services import backup_service


def main(raw: str) -> int:
    try:
        report = BackupRunReport.model_validate_json(raw)
    except ValidationError as exc:
        print(f"Resultado de la copia no válido: {exc}", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        run = backup_service.record_run(db, report)
        print(f"Copia registrada en ReMaKET: {'correcta' if run.succeeded else 'fallida'} ({run.id})")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main(sys.stdin.read()))
