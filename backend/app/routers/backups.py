from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import get_db
from app.models import User
from app.models.enums import Role
from app.schemas.backup import BackupStatusResponse
from app.services import backup_service

router = APIRouter()


@router.get("", response_model=BackupStatusResponse)
def get_backup_status(
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> BackupStatusResponse:
    """Estado de las copias de seguridad del servidor (solo lectura).

    Las copias las hace y las configura el servidor (playbook de Ansible), no
    ReMaKET: aquí solo se ve lo que ha registrado al terminar cada una.
    """
    return backup_service.status(db)
