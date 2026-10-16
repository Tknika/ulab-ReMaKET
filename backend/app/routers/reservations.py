from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.guards import require_role
from app.dependencies import PageDep, get_db
from app.models import User
from app.models.enums import Role
from app.schemas.reservation import (
    BulkCancelReservationsRequest,
    CancelReservationByTeacherRequest,
    CreateReservationRequest,
    ReservationListItem,
    TeacherReservationListItem,
)
from app.services import reservation_service

router = APIRouter()


@router.get("/me", response_model=list[ReservationListItem])
def get_my_reservations(
    page: PageDep,
    current_user: User = Depends(require_role(Role.STUDENT, Role.TEACHER)),
    db: Session = Depends(get_db),
) -> list[ReservationListItem]:
    return page.apply(reservation_service.list_student_reservations(db, current_user))


@router.post("", response_model=ReservationListItem, status_code=201)
def create_reservation(
    dto: CreateReservationRequest,
    current_user: User = Depends(require_role(Role.STUDENT, Role.TEACHER)),
    db: Session = Depends(get_db),
) -> ReservationListItem:
    return reservation_service.create_reservation(db, dto, current_user)


@router.delete("/{reservation_id}", status_code=204)
def cancel_my_reservation(
    reservation_id: str,
    current_user: User = Depends(require_role(Role.STUDENT, Role.TEACHER)),
    db: Session = Depends(get_db),
) -> None:
    reservation_service.cancel_student_reservation(db, reservation_id, current_user)


@router.get("/teacher", response_model=list[TeacherReservationListItem])
def list_teacher_reservations(
    page: PageDep,
    mockup_id: Annotated[str | None, Query()] = None,
    current_user: User = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[TeacherReservationListItem]:
    return page.apply(
        reservation_service.list_teacher_reservations(db, current_user, mockup_id)
    )


@router.patch("/teacher/bulk-cancel", status_code=204)
def bulk_cancel_reservations(
    dto: BulkCancelReservationsRequest,
    current_user: User = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    reservation_service.teacher_bulk_cancel_reservations(db, dto, current_user)


@router.patch("/{reservation_id}/teacher-cancel", status_code=204)
def teacher_cancel_reservation(
    reservation_id: str,
    dto: CancelReservationByTeacherRequest,
    current_user: User = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    reservation_service.teacher_cancel_reservation(db, reservation_id, dto, current_user)
