from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AvailabilitySlot, Mockup, Reservation, TrainingCenter, User
from app.models.enums import ReservationStatus
from app.policies import ensure_same_center, get_or_404
from app.queries import (
    RESERVATION_EAGER,
    SLOT_WITH_MOCKUP,
    center_mockup_ids,
    count_active_reservations_for_slot,
    first_image_url,
)
from app.schemas.availability_slot import (
    AvailabilitySlotResponse,
    BatchAvailabilityRequest,
    BulkCancelSlotsRequest,
    CancelSlotRequest,
    CreateAvailabilitySlotRequest,
)
from app.schemas.reservation import (
    BulkCancelReservationsRequest,
    CancelReservationByTeacherRequest,
    CreateReservationRequest,
    ReservationDeviceInfo,
    ReservationListItem,
    ReservationMockupInfo,
    ReservationSlotInfo,
    ReservationStudentInfo,
    ReservationVmInfo,
    TeacherReservationListItem,
)
from app.services import gateway_service, mockup_network, vm_access
from app.services.notifications import (
    notify_reservation_confirmed,
    notify_student_cancelled,
    notify_student_cancelled_many,
    notify_teachers_student_cancelled,
)
from app.services.vm_capacity import ensure_vm_capacity

_MADRID_TZ = ZoneInfo("Europe/Madrid")


def _assert_teacher_owns_mockup(db: Session, mockup_id: str, teacher: User) -> Mockup:
    mockup = get_or_404(db, Mockup, mockup_id, "Maqueta no encontrada")
    ensure_same_center(teacher, mockup)
    return mockup


def _res_count_for_slot(db: Session, slot_id: str) -> int:
    return count_active_reservations_for_slot(db, slot_id)


def _resolve_allowed_centers(
    db: Session, center_ids: list[str]
) -> list[TrainingCenter]:
    """Carga los centros indicados, validando que todos existen.

    Una lista vacía significa "abierto a cualquier centro" y devuelve [].
    """
    if not center_ids:
        return []
    unique_ids = list(dict.fromkeys(center_ids))
    centers = (
        db.query(TrainingCenter).filter(TrainingCenter.id.in_(unique_ids)).all()
    )
    if len(centers) != len(unique_ids):
        raise HTTPException(status_code=404, detail="Algún centro indicado no existe")
    return centers


def create_slot(
    db: Session, mockup_id: str, dto: CreateAvailabilitySlotRequest, teacher: User
) -> AvailabilitySlotResponse:
    _assert_teacher_owns_mockup(db, mockup_id, teacher)
    slot = AvailabilitySlot(
        id=str(uuid4()),
        mockup_id=mockup_id,
        starts_at=dto.starts_at,
        ends_at=dto.ends_at,
        capacity=dto.capacity,
        recurrence_group=dto.recurrence_group,
        allowed_centers=_resolve_allowed_centers(db, dto.allowed_center_ids),
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return AvailabilitySlotResponse.model_validate(slot)


def create_slots_batch(
    db: Session, mockup_id: str, dto: BatchAvailabilityRequest, teacher: User
) -> list[AvailabilitySlotResponse]:
    _assert_teacher_owns_mockup(db, mockup_id, teacher)

    recurrence_group = dto.recurrence_group or str(uuid4())
    allowed_centers = _resolve_allowed_centers(db, dto.allowed_center_ids)
    slots: list[AvailabilitySlot] = []

    current_date = dto.start_date
    while current_date <= dto.end_date:
        # weekday(): 0=Monday … 6=Sunday
        if current_date.weekday() in dto.weekdays:
            for r in dto.ranges:
                starts_at = datetime(
                    current_date.year,
                    current_date.month,
                    current_date.day,
                    r.start_time.hour,
                    r.start_time.minute,
                    tzinfo=_MADRID_TZ,
                )
                ends_at = datetime(
                    current_date.year,
                    current_date.month,
                    current_date.day,
                    r.end_time.hour,
                    r.end_time.minute,
                    tzinfo=_MADRID_TZ,
                )
                slot = AvailabilitySlot(
                    id=str(uuid4()),
                    mockup_id=mockup_id,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    capacity=dto.capacity,
                    recurrence_group=recurrence_group,
                    allowed_centers=list(allowed_centers),
                )
                db.add(slot)
                slots.append(slot)
        current_date += timedelta(days=1)

    db.commit()
    return [AvailabilitySlotResponse.model_validate(s) for s in slots]


def cancel_slot(
    db: Session, mockup_id: str, slot_id: str, dto: CancelSlotRequest, teacher: User
) -> AvailabilitySlotResponse:
    _assert_teacher_owns_mockup(db, mockup_id, teacher)
    slot = db.get(AvailabilitySlot, slot_id)
    if slot is None or slot.mockup_id != mockup_id:
        raise HTTPException(status_code=404, detail="Hueco no encontrado")

    slot.is_cancelled = True
    slot.cancellation_reason = dto.reason

    # Cancel all associated active reservations
    affected = (
        db.query(Reservation)
        .filter(
            Reservation.slot_id == slot_id,
            Reservation.status != ReservationStatus.CANCELLED,
        )
        .all()
    )
    for res in affected:
        res.status = ReservationStatus.CANCELLED
        res.cancellation_reason = dto.reason

    db.commit()
    db.refresh(slot)
    return AvailabilitySlotResponse.model_validate(slot)


def bulk_cancel_slots(
    db: Session, mockup_id: str, dto: BulkCancelSlotsRequest, teacher: User
) -> list[AvailabilitySlotResponse]:
    _assert_teacher_owns_mockup(db, mockup_id, teacher)
    results = []
    to_notify: list[Reservation] = []
    for slot_id in dto.slot_ids:
        slot = db.get(AvailabilitySlot, slot_id)
        if slot is None or slot.mockup_id != mockup_id:
            continue
        slot.is_cancelled = True
        slot.cancellation_reason = dto.reason
        affected = (
            db.query(Reservation)
            .filter(
                Reservation.slot_id == slot_id,
                Reservation.status != ReservationStatus.CANCELLED,
            )
            .options(*RESERVATION_EAGER)
            .all()
        )
        for res in affected:
            res.status = ReservationStatus.CANCELLED
            res.cancellation_reason = dto.reason
            to_notify.append(res)
        results.append(slot)
    db.commit()

    # Notify each affected student (best-effort)
    notify_student_cancelled_many(to_notify, dto.reason)

    return [AvailabilitySlotResponse.model_validate(s) for s in results]


def _devices(mockup: Mockup) -> list[ReservationDeviceInfo]:
    """Equipos de la maqueta con su dirección desde IsardVDI (si tiene gateway)."""
    published = mockup.gateway.published_subnet if mockup.gateway is not None else None
    if not published:
        return []
    return [
        ReservationDeviceInfo(
            name=d.name, address=address, reachable=gateway_service.device_reachable(d, mockup.gateway)
        )
        for d in mockup.devices
        if (address := mockup_network.published_ip(d.ip, mockup.lan_subnet, published))
    ]


def _build_reservation_list_item(
    r: Reservation, vm: ReservationVmInfo | None = None
) -> ReservationListItem:
    mockup = r.mockup
    return ReservationListItem(
        vm=vm,
        id=r.id,
        status=r.status,
        cancellation_reason=r.cancellation_reason,
        created_at=r.created_at,
        mockup=ReservationMockupInfo(
            id=mockup.id, slug=mockup.slug, name=mockup.name,
            image_url=first_image_url(mockup.images),
            devices=_devices(mockup),
        ),
        slot=ReservationSlotInfo(
            id=r.slot.id, starts_at=r.slot.starts_at, ends_at=r.slot.ends_at
        ),
    )


def _build_teacher_reservation_item(
    r: Reservation, vm: ReservationVmInfo | None = None
) -> TeacherReservationListItem:
    base = _build_reservation_list_item(r, vm)
    student = r.student
    tc_name = student.training_center.name if student.training_center else None
    return TeacherReservationListItem(
        **base.model_dump(),
        student=ReservationStudentInfo(
            id=student.id,
            first_name=student.first_name,
            last_name=student.last_name,
            email=student.email,
            training_center_name=tc_name,
        ),
    )


def list_student_reservations(db: Session, student: User) -> list[ReservationListItem]:
    reservations = (
        db.query(Reservation)
        .filter(Reservation.student_id == student.id)
        .options(*RESERVATION_EAGER)
        .all()
    )
    vms = vm_access.vm_info(db, reservations)
    return [_build_reservation_list_item(r, vms[r.id]) for r in reservations]


def create_reservation(
    db: Session, dto: CreateReservationRequest, student: User
) -> ReservationListItem:
    slot = (
        db.query(AvailabilitySlot)
        .filter(AvailabilitySlot.id == dto.slot_id)
        .options(*SLOT_WITH_MOCKUP)
        .with_for_update()
        .first()
    )
    if slot is None or slot.is_cancelled:
        raise HTTPException(status_code=404, detail="Hueco no disponible")

    # Restricción por centro: si el hueco tiene centros permitidos, el alumno
    # debe pertenecer a uno de ellos. Lista vacía = abierto a cualquier centro.
    if slot.allowed_centers:
        allowed_ids = {c.id for c in slot.allowed_centers}
        if student.training_center_id not in allowed_ids:
            raise HTTPException(
                status_code=403,
                detail="Tu centro no tiene permitido reservar esta franja",
            )

    # Check capacity (el bloqueo anterior evita que dos reservas concurrentes
    # superen el aforo del hueco)
    current_count = _res_count_for_slot(db, slot.id)
    if current_count >= slot.capacity:
        raise HTTPException(status_code=409, detail="El hueco está completo")

    # Check student hasn't already reserved this slot
    existing = (
        db.query(Reservation)
        .filter(
            Reservation.slot_id == slot.id,
            Reservation.student_id == student.id,
            Reservation.status != ReservationStatus.CANCELLED,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Ya tienes una reserva en este hueco")

    # Límite de máquinas simultáneas en IsardVDI (solo maquetas con plantilla).
    ensure_vm_capacity(db, slot)

    reservation = Reservation(
        id=str(uuid4()),
        mockup_id=slot.mockup_id,
        slot_id=slot.id,
        student_id=student.id,
        status=ReservationStatus.CONFIRMED,
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)

    # Reload with relations for response and email
    full = (
        db.query(Reservation)
        .filter(Reservation.id == reservation.id)
        .options(*RESERVATION_EAGER)
        .first()
    )

    # Notificar al alumno (con .ics) y a los profesores del centro (best-effort)
    notify_reservation_confirmed(db, full, student)

    return _build_reservation_list_item(full)


def cancel_student_reservation(
    db: Session, reservation_id: str, student: User
) -> None:
    reservation = (
        db.query(Reservation)
        .filter(Reservation.id == reservation_id)
        .options(*RESERVATION_EAGER)
        .first()
    )
    if reservation is None or reservation.student_id != student.id:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    if reservation.status == ReservationStatus.CANCELLED:
        raise HTTPException(status_code=409, detail="La reserva ya está cancelada")
    reservation.status = ReservationStatus.CANCELLED
    db.commit()

    # Notificar a los profesores del centro (best-effort)
    notify_teachers_student_cancelled(db, reservation)


def list_teacher_reservations(
    db: Session, teacher: User, mockup_id: str | None
) -> list[TeacherReservationListItem]:
    ids = center_mockup_ids(db, teacher.training_center_id)

    q = (
        db.query(Reservation)
        .filter(Reservation.mockup_id.in_(ids))
        .options(*RESERVATION_EAGER)
    )
    if mockup_id:
        q = q.filter(Reservation.mockup_id == mockup_id)

    reservations = q.all()
    # El profesorado del centro de la maqueta también ve el enlace, para poder
    # ayudar al alumno si tiene problemas para conectarse.
    vms = vm_access.vm_info(db, reservations)
    return [_build_teacher_reservation_item(r, vms[r.id]) for r in reservations]


def teacher_cancel_reservation(
    db: Session, reservation_id: str, dto: CancelReservationByTeacherRequest, teacher: User
) -> None:
    reservation = (
        db.query(Reservation)
        .filter(Reservation.id == reservation_id)
        .options(*RESERVATION_EAGER)
        .first()
    )
    if reservation is None:
        raise HTTPException(status_code=404, detail="Reserva no encontrada")
    if reservation.mockup.training_center_id != teacher.training_center_id:
        raise HTTPException(status_code=403, detail="Permisos insuficientes")
    if reservation.status == ReservationStatus.CANCELLED:
        raise HTTPException(status_code=409, detail="La reserva ya está cancelada")
    reservation.status = ReservationStatus.CANCELLED
    reservation.cancellation_reason = dto.reason
    db.commit()

    # Notificar al alumno (best-effort)
    notify_student_cancelled(reservation, dto.reason)


def teacher_bulk_cancel_reservations(
    db: Session, dto: BulkCancelReservationsRequest, teacher: User
) -> None:
    center_ids = set(center_mockup_ids(db, teacher.training_center_id))
    to_notify: list[Reservation] = []
    for res_id in dto.reservation_ids:
        reservation = (
            db.query(Reservation)
            .filter(Reservation.id == res_id)
            .options(*RESERVATION_EAGER)
            .first()
        )
        if reservation is None:
            continue
        if reservation.mockup_id not in center_ids:
            continue
        if reservation.status == ReservationStatus.CANCELLED:
            continue
        reservation.status = ReservationStatus.CANCELLED
        reservation.cancellation_reason = dto.reason
        to_notify.append(reservation)
    db.commit()

    # Notificar a cada alumno (best-effort)
    notify_student_cancelled_many(to_notify, dto.reason)
