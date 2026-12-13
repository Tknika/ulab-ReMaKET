"""Historial de suplantaciones: lo que queda en la base de datos.

Cada suplantación es una fila de ``impersonation_sessions`` que se crea al
emitir el token (`app.services.impersonation_service.start`); su id va en el
token como ``jti``. Cada petición hecha con él deja una fila en
``impersonation_requests`` (`app.auth.guards.get_auth_context`), y «Volver a mi
sesión» anota el fin. Todo ello, además de la línea ``AUDIT`` del log.

Un token de suplantación sin fila (p. ej. emitido antes de que existiera el
historial, o ya borrada por la retención) no vale: así ninguna petición
suplantada queda fuera del historial. Tampoco vale el de una suplantación
terminada: «Volver a mi sesión» revoca el token. Si se cierra la pestaña sin
volver, vale hasta que caduca.

La administración lo consulta en «Administración → Suplantaciones»
(``GET /admin/impersonations``). Se conserva ``IMPERSONATION_RETENTION_DAYS``
días desde el inicio; lo más antiguo lo borra ``retention-worker`` (`purge`).

Este módulo no importa nada de `app.auth.guards`, que lo usa en cada petición.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app import events
from app.config import settings
from app.exceptions import NotFoundError
from app.models import ImpersonationRequest, ImpersonationSession, User
from app.schemas.impersonation import (
    ImpersonationPage,
    ImpersonationRequestResponse,
    ImpersonationSessionResponse,
)

#: Zona en la que se interpretan los filtros por fecha (la de la web).
MADRID_TZ = ZoneInfo("Europe/Madrid")
#: Longitud máxima de la ruta que se guarda (la columna).
PATH_MAX = 2048
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Escritura ─────────────────────────────────────────────────────────────────


def open_session(
    db: Session,
    session_id: str,
    actor: User,
    target: User,
    *,
    read_only: bool,
    expires_at: datetime,
) -> ImpersonationSession:
    """Registra el inicio de la suplantación del token con ``jti`` = ``session_id``.

    Sin commit: lo hace quien emite el token.
    """
    session = ImpersonationSession(
        id=session_id,
        actor_id=actor.id,
        actor_email=actor.email,
        actor_role=actor.role,
        user_id=target.id,
        user_email=target.email,
        user_role=target.role,
        read_only=read_only,
        started_at=_now(),
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()
    return session


def record_request(
    db: Session, session_id: str | None, actor: User, target: User, method: str, path: str
) -> bool:
    """Registra una petición hecha con el token de ``session_id``.

    Devuelve False, sin registrar nada, si la suplantación no existe, no es
    de ``actor`` sobre ``target`` o ya ha terminado: el token no debe valer. Hace commit, para
    que la petición quede aunque después falle o se rechace.
    """
    if session_id is None:
        return False
    session = db.get(ImpersonationSession, session_id)
    if (
        session is None
        or session.actor_id != actor.id
        or session.user_id != target.id
        or session.ended_at is not None
    ):
        return False
    db.add(ImpersonationRequest(session_id=session.id, at=_now(), method=method, path=path[:PATH_MAX]))
    db.commit()
    return True


def close_session(db: Session, session_id: str | None) -> None:
    """Anota el fin («Volver a mi sesión»): desde ahí, el token deja de valer."""
    if session_id is None:
        return
    session = db.get(ImpersonationSession, session_id)
    if session is not None and session.ended_at is None:
        session.ended_at = _now()
        db.commit()


def purge(db: Session, now: datetime | None = None) -> int:
    """Borra las suplantaciones (y sus peticiones) de más de la retención. Devuelve cuántas."""
    cutoff = (now or _now()) - timedelta(days=settings.impersonation_retention_days)
    result = db.execute(
        delete(ImpersonationSession)
        .where(ImpersonationSession.started_at < cutoff)
        .returning(ImpersonationSession.id)
    )
    deleted = len(result.all())
    if deleted:
        # Sentencia masiva de Core: los hooks de eventos no la ven.
        events.touch(db, ImpersonationSession, "impersonations.changed", id=None)
    db.commit()
    return deleted


# ── Consulta ──────────────────────────────────────────────────────────────────


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=MADRID_TZ)


def list_sessions(
    db: Session,
    *,
    q: str | None = None,
    user_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> ImpersonationPage:
    """Suplantaciones, de la más reciente a la más antigua.

    ``q`` busca en el email de quien suplanta y en el del suplantado;
    ``user_id``, en cualquiera de las dos partes. ``date_from`` y ``date_to``
    (incluido) filtran por el día de inicio, en hora de Madrid.
    """
    filters = []
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(ImpersonationSession.actor_email.ilike(pattern), ImpersonationSession.user_email.ilike(pattern))
        )
    if user_id:
        filters.append(or_(ImpersonationSession.actor_id == user_id, ImpersonationSession.user_id == user_id))
    if date_from is not None:
        filters.append(ImpersonationSession.started_at >= _day_start(date_from))
    if date_to is not None:
        filters.append(ImpersonationSession.started_at < _day_start(date_to + timedelta(days=1)))

    total = db.scalar(select(func.count()).select_from(ImpersonationSession).where(*filters)) or 0
    stats = (
        select(
            ImpersonationRequest.session_id,
            func.count().label("request_count"),
            func.max(ImpersonationRequest.at).label("last_request_at"),
        )
        .group_by(ImpersonationRequest.session_id)
        .subquery()
    )
    rows = db.execute(
        select(ImpersonationSession, stats.c.request_count, stats.c.last_request_at)
        .outerjoin(stats, stats.c.session_id == ImpersonationSession.id)
        .where(*filters)
        .order_by(ImpersonationSession.started_at.desc(), ImpersonationSession.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        ImpersonationSessionResponse.model_validate(
            {
                **{c.key: getattr(s, c.key) for c in ImpersonationSession.__table__.columns},
                "request_count": count or 0,
                "last_request_at": last,
            }
        )
        for s, count, last in rows
    ]
    return ImpersonationPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        retention_days=settings.impersonation_retention_days,
    )


def list_requests(db: Session, session_id: str) -> list[ImpersonationRequestResponse]:
    """Peticiones de una suplantación, por orden."""
    if db.get(ImpersonationSession, session_id) is None:
        raise NotFoundError("Suplantación no encontrada")
    rows = db.scalars(
        select(ImpersonationRequest)
        .where(ImpersonationRequest.session_id == session_id)
        .order_by(ImpersonationRequest.at, ImpersonationRequest.id)
    ).all()
    return [ImpersonationRequestResponse.model_validate(r) for r in rows]
