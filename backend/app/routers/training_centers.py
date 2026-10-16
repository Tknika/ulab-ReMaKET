from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import PageDep, get_db
from app.models import User
from app.models.enums import Role
from app.schemas.training_center import (
    CreateTrainingCenterRequest,
    ManagedTrainingCenterResponse,
    PublicTrainingCenterResponse,
    UpdateTrainingCenterRequest,
)
from app.services import training_center_service

router = APIRouter()


@router.get("/public", response_model=list[PublicTrainingCenterResponse])
def list_public(db: Session = Depends(get_db)) -> list[PublicTrainingCenterResponse]:
    return training_center_service.list_public_centers(db)


@router.get("", response_model=list[ManagedTrainingCenterResponse])
def list_centers(
    page: PageDep,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ManagedTrainingCenterResponse]:
    return page.apply(training_center_service.list_all_centers(db))


@router.post("", response_model=ManagedTrainingCenterResponse, status_code=201)
def create_center(
    dto: CreateTrainingCenterRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedTrainingCenterResponse:
    return training_center_service.create_center(db, dto)


@router.patch("/{center_id}", response_model=ManagedTrainingCenterResponse)
def update_center(
    center_id: str,
    dto: UpdateTrainingCenterRequest,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> ManagedTrainingCenterResponse:
    return training_center_service.update_center(db, center_id, dto)


@router.delete("/{center_id}", status_code=204)
def delete_center(
    center_id: str,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    training_center_service.delete_center(db, center_id)
