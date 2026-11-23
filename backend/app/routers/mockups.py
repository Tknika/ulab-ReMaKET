from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import PageDep, get_db
from app.models import User
from app.models.enums import Role
from app.schemas.availability_slot import (
    AvailabilitySlotResponse,
    BatchAvailabilityRequest,
    BulkCancelSlotsRequest,
    CancelSlotRequest,
    CreateAvailabilitySlotRequest,
)
from app.schemas.isard import IsardTemplateResponse
from app.schemas.mockup import (
    AdminMockupSummary,
    AdminStatisticsResponse,
    ManagedMockupDetail,
    ManagedMockupInput,
    ManagedMockupSummary,
    PublicMockupDetail,
    PublicMockupListItem,
    TeacherResourceResponse,
)
from app.services import isard_catalog, mockup_service, reservation_service

router = APIRouter()


# ─── Public ───────────────────────────────────────────────────────────────────

@router.get("/public", response_model=list[PublicMockupListItem])
def list_public(
    page: PageDep,
    db: Session = Depends(get_db),
) -> list[PublicMockupListItem]:
    return page.apply(mockup_service.list_public_mockups(db))


@router.get("/public/{slug}", response_model=PublicMockupDetail)
def get_public(slug: str, db: Session = Depends(get_db)) -> PublicMockupDetail:
    return mockup_service.get_public_mockup_by_slug(db, slug)


@router.get("/teacher/{slug}/teaching-resources", response_model=list[TeacherResourceResponse])
def get_teaching_resources(
    slug: str,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[TeacherResourceResponse]:
    return mockup_service.get_teaching_resources_for_slug(db, slug)


# ─── Admin ────────────────────────────────────────────────────────────────────

@router.get("/admin", response_model=list[AdminMockupSummary])
def list_admin(
    page: PageDep,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[AdminMockupSummary]:
    return page.apply(mockup_service.list_admin_mockups(db))


@router.get("/admin/statistics", response_model=AdminStatisticsResponse)
def get_statistics(
    training_center_id: Annotated[str | None, Query()] = None,
    mockup_id: Annotated[str | None, Query()] = None,
    from_date: Annotated[str | None, Query(alias="from")] = None,
    to_date: Annotated[str | None, Query(alias="to")] = None,
    current_user: User = Depends(require_role(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> AdminStatisticsResponse:
    return mockup_service.get_admin_statistics(db, training_center_id, mockup_id, from_date, to_date)


# ─── Teacher management ───────────────────────────────────────────────────────

@router.get("/manage", response_model=list[ManagedMockupSummary])
def list_managed(
    page: PageDep,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[ManagedMockupSummary]:
    return page.apply(mockup_service.list_managed_mockups(db, current_user))


@router.get("/manage/isard-templates", response_model=list[IsardTemplateResponse])
def list_isard_templates(
    search: Annotated[str | None, Query(max_length=100)] = None,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[IsardTemplateResponse]:
    """Plantillas de IsardVDI del profesorado del centro, asignables a una maqueta.

    Se declara antes que ``/manage/{mockup_id}`` para que no lo capture.
    """
    return [
        IsardTemplateResponse(
            id=t.id, name=t.name, description=t.description, owner=t.owner
        )
        for t in isard_catalog.list_for_center(db, current_user.training_center, search)
    ]


@router.get("/manage/{mockup_id}", response_model=ManagedMockupDetail)
def get_managed_mockup(
    mockup_id: str,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ManagedMockupDetail:
    return mockup_service.get_managed_mockup(db, mockup_id, current_user)


@router.post("/manage", response_model=ManagedMockupDetail, status_code=201)
def create_mockup(
    dto: ManagedMockupInput,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ManagedMockupDetail:
    return mockup_service.create_mockup(db, dto, current_user)


@router.patch("/manage/{mockup_id}", response_model=ManagedMockupDetail)
def update_mockup(
    mockup_id: str,
    dto: ManagedMockupInput,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ManagedMockupDetail:
    return mockup_service.update_mockup(db, mockup_id, dto, current_user)


@router.delete("/manage/{mockup_id}", status_code=204)
def delete_mockup(
    mockup_id: str,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> None:
    mockup_service.delete_mockup(db, mockup_id, current_user)


# ─── Availability slots ───────────────────────────────────────────────────────

@router.post("/manage/{mockup_id}/slots", response_model=AvailabilitySlotResponse, status_code=201)
def create_slot(
    mockup_id: str,
    dto: CreateAvailabilitySlotRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> AvailabilitySlotResponse:
    return reservation_service.create_slot(db, mockup_id, dto, current_user)


@router.post("/manage/{mockup_id}/slots/batch", response_model=list[AvailabilitySlotResponse], status_code=201)
def create_slots_batch(
    mockup_id: str,
    dto: BatchAvailabilityRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[AvailabilitySlotResponse]:
    return reservation_service.create_slots_batch(db, mockup_id, dto, current_user)


@router.patch("/manage/{mockup_id}/slots/{slot_id}/cancel", response_model=AvailabilitySlotResponse)
def cancel_slot(
    mockup_id: str,
    slot_id: str,
    dto: CancelSlotRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> AvailabilitySlotResponse:
    return reservation_service.cancel_slot(db, mockup_id, slot_id, dto, current_user)


@router.patch("/manage/{mockup_id}/slots/bulk-cancel", response_model=list[AvailabilitySlotResponse])
def bulk_cancel_slots(
    mockup_id: str,
    dto: BulkCancelSlotsRequest,
    current_user: User = Depends(require_role(Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[AvailabilitySlotResponse]:
    return reservation_service.bulk_cancel_slots(db, mockup_id, dto, current_user)
