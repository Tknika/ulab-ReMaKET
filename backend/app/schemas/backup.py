from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BackupRunReport(BaseModel):
    """Resultado de una copia, tal como lo envía ``scripts/backup.sh``."""

    started_at: datetime
    finished_at: datetime
    succeeded: bool
    host: str | None = Field(default=None, max_length=255)
    repository: str | None = Field(default=None, max_length=512)
    snapshot_id: str | None = Field(default=None, max_length=64)
    total_bytes: int | None = Field(default=None, ge=0)
    added_bytes: int | None = Field(default=None, ge=0)
    snapshot_count: int | None = Field(default=None, ge=0)
    keep_daily: int | None = Field(default=None, ge=0)
    keep_weekly: int | None = Field(default=None, ge=0)
    keep_monthly: int | None = Field(default=None, ge=0)
    error: str | None = None

    model_config = {"extra": "forbid"}


class BackupRunResponse(BaseModel):
    """Una copia de seguridad del servidor."""

    id: str
    started_at: datetime
    finished_at: datetime
    succeeded: bool
    version: str | None
    host: str | None
    repository: str | None
    snapshot_id: str | None
    total_bytes: int | None
    added_bytes: int | None
    snapshot_count: int | None
    keep_daily: int | None
    keep_weekly: int | None
    keep_monthly: int | None
    error: str | None

    model_config = ConfigDict(from_attributes=True)


class BackupStatusResponse(BaseModel):
    """Estado de las copias de seguridad del servidor (solo lectura).

    ReMaKET no hace las copias: las registra el servidor al terminar cada una.
    La última correcta tiene que ser más reciente que ``max_age_hours``; si no,
    o si no hay ninguna, la pantalla avisa.
    """

    max_age_hours: int
    last_success: BackupRunResponse | None
    runs: list[BackupRunResponse]
