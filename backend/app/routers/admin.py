"""Administración: consultas que solo ve la administración.

Hoy, el historial de suplantaciones (`app.services.impersonation_history`).
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import get_db
from app.models.enums import Role
from app.schemas.impersonation import ImpersonationPage, ImpersonationRequestResponse
from app.services import impersonation_history
from app.services.impersonation_history import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE

router = APIRouter(dependencies=[Depends(require_role(Role.ADMIN))])


@router.get("/impersonations", response_model=ImpersonationPage)
def list_impersonations(
    q: str | None = Query(
        default=None, max_length=255, description="Parte del email de quien suplanta o del suplantado"
    ),
    user_id: str | None = Query(default=None, description="Quien suplanta o el suplantado"),
    date_from: date | None = Query(default=None, description="Desde este día (hora de Madrid)"),
    date_to: date | None = Query(default=None, description="Hasta este día, incluido (hora de Madrid)"),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ImpersonationPage:
    """Historial de suplantaciones, de la más reciente a la más antigua.

    Se conservan ``IMPERSONATION_RETENTION_DAYS`` días (``retention_days``).
    """
    return impersonation_history.list_sessions(
        db,
        q=q,
        user_id=user_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get("/impersonations/{session_id}/requests", response_model=list[ImpersonationRequestResponse])
def list_impersonation_requests(
    session_id: str, db: Session = Depends(get_db)
) -> list[ImpersonationRequestResponse]:
    """Peticiones hechas durante una suplantación (método, ruta y hora)."""
    return impersonation_history.list_requests(db, session_id)
