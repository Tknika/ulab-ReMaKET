"""Copias de la configuración de los gateways y detección de cambios manuales.

ReMaKET pide el ``/export`` al gateway con la acción ``backup`` en la
respuesta del heartbeat:

- cada ``GATEWAY_BACKUP_MINUTES``;
- en cuanto aplica una configuración nueva;
- cuando la administración lo pide (*Hacer una copia ahora*).

Además, el agente lo envía justo antes y justo después de aplicar una
configuración nueva: lo tocado a mano desde la copia anterior se compara antes
de que la configuración lo mezcle, y lo que se toque después ya se compara con
la copia de la configuración aplicada.

El gateway lo envía a ``POST /gateways/backup``. Se guarda sin los scripts de
ReMaKET y solo si la configuración ha cambiado. Se conservan las últimas
``GATEWAY_BACKUP_KEEP``.

**Cambio manual:** la configuración cambió desde la copia anterior y ReMaKET
no ha aplicado ninguna en medio, con la misma versión de RouterOS (una
actualización cambia el formato del export). Alguien entró en el gateway y lo
tocó a mano: se avisa a la administración (``gateway-monitor-worker``) y la
copia queda marcada hasta que alguien la da por revisada.
"""

import difflib
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, undefer

from app.config import settings
from app.exceptions import NotFoundError
from app.integrations.routeros import export
from app.models import Gateway, GatewayBackup, User

#: Si el gateway no envía la copia pedida, se le vuelve a pedir pasado este rato.
RETRY_AFTER = timedelta(minutes=10)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


def due(gateway: Gateway, now: datetime) -> bool:
    """¿Toca pedirle una copia en este heartbeat? (sin ``commit``; anota la petición)."""
    requested = _aware(gateway.backup_requested_at)
    if requested is not None and now - requested < RETRY_AFTER:
        return False
    checked = _aware(gateway.backup_checked_at)
    applied = _aware(gateway.config_applied_at)
    wanted = (
        checked is None
        or now - checked >= timedelta(minutes=max(5, settings.gateway_backup_minutes))
        or (applied is not None and applied > checked)
    )
    if wanted:
        gateway.backup_requested_at = now
    return wanted


def record(db: Session, gateway: Gateway, text: str, secret: str, now: datetime) -> GatewayBackup | None:
    """Guarda el ``/export`` si ha cambiado; devuelve la copia nueva (o ``None``)."""
    content = export.clean(text, secret)
    digest = export.digest(content)
    previous = gateway.backups[0] if gateway.backups else None
    checked = _aware(gateway.backup_checked_at)
    gateway.backup_checked_at = now
    gateway.backup_requested_at = None
    if previous is not None and previous.digest == digest:
        db.commit()
        return None

    applied = _aware(gateway.config_applied_at)
    applied_in_between = applied is not None and (checked is None or applied > checked)
    changed = export.changed_sections(previous.content, content) if previous else None
    manual = (
        previous is not None
        and bool(changed)  # solo cambió lo que RouterOS cambia por su cuenta: no es manual
        and not applied_in_between
        and previous.routeros_version == gateway.routeros_version
    )
    backup = GatewayBackup(
        gateway=gateway,
        created_at=now,
        routeros_version=gateway.routeros_version,
        digest=digest,
        content=content,
        manual_change=manual,
        changed_sections=changed,
    )
    db.add(backup)
    db.flush()
    # Se recargan en orden (la nueva primero) para quitar las más antiguas.
    db.expire(gateway, ["backups"])
    for old in gateway.backups[max(1, settings.gateway_backup_keep):]:
        db.delete(old)
    db.commit()
    return backup


def _get(db: Session, gateway_id: str, backup_id: str) -> GatewayBackup:
    backup = db.get(GatewayBackup, backup_id)
    if backup is None or backup.gateway_id != gateway_id:
        raise NotFoundError("Copia no encontrada")
    return backup


def list_for(db: Session, gateway_id: str) -> list[GatewayBackup]:
    gateway = db.get(Gateway, gateway_id)
    if gateway is None:
        raise NotFoundError("Gateway no encontrado")
    # Con el contenido (para el tamaño), en una sola consulta.
    return (
        db.query(GatewayBackup)
        .options(undefer(GatewayBackup.content))
        .filter(GatewayBackup.gateway_id == gateway_id)
        .order_by(GatewayBackup.created_at.desc())
        .all()
    )


def content(db: Session, gateway_id: str, backup_id: str) -> tuple[GatewayBackup, str]:
    backup = _get(db, gateway_id, backup_id)
    return backup, backup.content


def diff(db: Session, gateway_id: str, backup_id: str) -> str:
    """Cambios respecto a la copia anterior (diff unificado; vacío si es la primera)."""
    backup = _get(db, gateway_id, backup_id)
    older = [b for b in backup.gateway.backups if _aware(b.created_at) < _aware(backup.created_at)]
    if not older:
        return ""
    previous = older[0]

    def body(text: str) -> list[str]:
        # Sin la cabecera de comentarios, que solo cambia la fecha.
        return [line for line in text.splitlines() if not line.startswith("#")]

    return "\n".join(
        difflib.unified_diff(
            body(previous.content),
            body(backup.content),
            fromfile=f"{_aware(previous.created_at):%Y-%m-%d %H:%M} UTC",
            tofile=f"{_aware(backup.created_at):%Y-%m-%d %H:%M} UTC",
            lineterm="",
        )
    )


def review(db: Session, gateway_id: str, backup_id: str, admin: User) -> GatewayBackup:
    backup = _get(db, gateway_id, backup_id)
    backup.reviewed_at = datetime.now(timezone.utc)
    backup.reviewed_by_id = admin.id
    db.commit()
    db.refresh(backup)
    return backup


def unreviewed_manual_change(gateway: Gateway) -> GatewayBackup | None:
    """El último cambio manual que nadie ha revisado (para la lista de gateways)."""
    return next((b for b in gateway.backups if b.manual_change and b.reviewed_at is None), None)
