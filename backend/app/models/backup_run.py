from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class BackupRun(Base):
    """Una copia de seguridad del servidor, tal como la registra quien la hace.

    Las copias las hace el servidor, fuera de la aplicación (``scripts/backup.sh``
    desde un temporizador de systemd que instala el playbook). Al terminar, el
    script deja aquí el resultado con ``python -m app.cli.backup_report``:
    ReMaKET solo lo muestra y avisa de los fallos, sin ningún poder sobre las
    copias ni sobre su repositorio.
    """

    __tablename__ = "backup_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Versión de ReMaKET desplegada al hacer la copia (la que hay que desplegar
    # para restaurarla).
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Nombre con el que el servidor firma sus copias en el repositorio y
    # repositorio, sin credenciales (p. ej. ``s3:https://s3.example.org/remaket``).
    host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    repository: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Resultado de restic: id del snapshot, tamaño de lo copiado, lo que ha
    # añadido al repositorio (tras deduplicar) y snapshots que se conservan.
    snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    added_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    snapshot_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Retención aplicada (copias diarias, semanales y mensuales que se guardan).
    keep_daily: Mapped[int | None] = mapped_column(Integer, nullable=True)
    keep_weekly: Mapped[int | None] = mapped_column(Integer, nullable=True)
    keep_monthly: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Si falló: las últimas líneas de la salida del script.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
