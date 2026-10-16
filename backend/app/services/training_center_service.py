from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.exceptions import ConflictError
from app.models import Mockup, TrainingCenter, User
from app.schemas.training_center import (
    CreateTrainingCenterRequest,
    ManagedTrainingCenterResponse,
    PublicTrainingCenterResponse,
    UpdateTrainingCenterRequest,
)


def list_public_centers(db: Session) -> list[PublicTrainingCenterResponse]:
    centers = db.query(TrainingCenter).all()
    return [
        PublicTrainingCenterResponse(
            id=c.id,
            name=c.name,
            code=c.code,
            logo_url=c.logo_url,
            website_url=c.website_url,
        )
        for c in centers
    ]


def list_all_centers(db: Session) -> list[ManagedTrainingCenterResponse]:
    centers = db.query(TrainingCenter).all()
    return [ManagedTrainingCenterResponse.model_validate(c) for c in centers]


def create_center(
    db: Session, dto: CreateTrainingCenterRequest
) -> ManagedTrainingCenterResponse:
    existing = db.query(TrainingCenter).filter(TrainingCenter.code == dto.code).first()
    if existing:
        raise HTTPException(status_code=409, detail="Ya existe un centro con ese código")
    center = TrainingCenter(
        id=str(uuid4()),
        name=dto.name,
        code=dto.code,
        description=dto.description,
        logo_url=dto.logo_url,
        website_url=dto.website_url,
    )
    db.add(center)
    db.commit()
    db.refresh(center)
    return ManagedTrainingCenterResponse.model_validate(center)


def update_center(
    db: Session, center_id: str, dto: UpdateTrainingCenterRequest
) -> ManagedTrainingCenterResponse:
    center = db.get(TrainingCenter, center_id)
    if center is None:
        raise HTTPException(status_code=404, detail="Centro no encontrado")
    if center.code != dto.code:
        existing = db.query(TrainingCenter).filter(TrainingCenter.code == dto.code).first()
        if existing:
            raise HTTPException(status_code=409, detail="Ya existe un centro con ese código")
    center.name = dto.name
    center.code = dto.code
    center.description = dto.description
    center.logo_url = dto.logo_url
    center.website_url = dto.website_url
    db.commit()
    db.refresh(center)
    return ManagedTrainingCenterResponse.model_validate(center)


def delete_center(db: Session, center_id: str) -> None:
    center = db.get(TrainingCenter, center_id)
    if center is None:
        raise HTTPException(status_code=404, detail="Centro no encontrado")
    has_users = db.query(User).filter(User.training_center_id == center_id).first() is not None
    has_mockups = (
        db.query(Mockup).filter(Mockup.training_center_id == center_id).first() is not None
    )
    if has_users or has_mockups:
        raise ConflictError(
            "No se puede eliminar el centro: tiene usuarios o maquetas asociadas"
        )
    db.delete(center)
    db.commit()
