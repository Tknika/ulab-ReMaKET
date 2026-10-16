"""Orquestación de notificaciones por email.

Punto único para decidir *a quién* se notifica cada evento de dominio. El
bloque "best-effort" (nunca romper el flujo de negocio si el correo falla)
está centralizado aquí, de modo que los services solo emiten el evento.
"""

import logging

from sqlalchemy.orm import Session

from app.models import Reservation, User
from app.queries import full_name, teachers_of_center
from app.services.email_service import (
    send_cancellation_notification_to_student,
    send_cancellation_notification_to_teachers,
    send_reservation_confirmation_email,
    send_teacher_notification_email,
    send_vm_ready_email,
)

logger = logging.getLogger(__name__)


def _safe_send(action: str, fn, *args, **kwargs) -> None:
    """Ejecuta un envío ignorando cualquier error y dejando traza en el log."""
    try:
        fn(*args, **kwargs)
    except Exception:  # noqa: BLE001 - best-effort deliberado
        logger.exception("Fallo al enviar el correo de '%s'", action)


def notify_reservation_confirmed(
    db: Session, reservation: Reservation, student: User
) -> None:
    """Notifica al alumno (con .ics) y a los profesores del centro."""
    mockup = reservation.mockup
    slot = reservation.slot

    _safe_send(
        "confirmación de reserva",
        send_reservation_confirmation_email,
        to=student.email,
        student_name=full_name(student),
        mockup_name=mockup.name,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        reservation_id=reservation.id,
        locale=student.locale.value,
    )

    center = student.training_center
    for teacher in teachers_of_center(db, mockup.training_center_id):
        _safe_send(
            "nueva reserva a profesor",
            send_teacher_notification_email,
            to=teacher.email,
            teacher_name=full_name(teacher),
            mockup_name=mockup.name,
            student_name=full_name(student),
            student_email=student.email,
            training_center_name=center.name if center else None,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            locale=teacher.locale.value,
        )


def notify_student_cancelled(reservation: Reservation, reason: str | None) -> None:
    """Notifica al alumno que su reserva ha sido cancelada por el profesorado."""
    student = reservation.student
    _safe_send(
        "cancelación a alumno",
        send_cancellation_notification_to_student,
        to=student.email,
        student_name=full_name(student),
        mockup_name=reservation.mockup.name,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
        reason=reason,
        locale=student.locale.value,
    )


def notify_student_cancelled_many(
    reservations: list[Reservation], reason: str | None
) -> None:
    """Notifica la cancelación a varios alumnos."""
    for reservation in reservations:
        notify_student_cancelled(reservation, reason)


def notify_teachers_student_cancelled(db: Session, reservation: Reservation) -> None:
    """Notifica a los profesores del centro que un alumno canceló su reserva."""
    student = reservation.student
    center = student.training_center
    teachers = teachers_of_center(db, reservation.mockup.training_center_id)
    if not teachers:
        return
    _safe_send(
        "cancelación a profesores",
        send_cancellation_notification_to_teachers,
        teachers=[
            (t.email, full_name(t), t.locale.value) for t in teachers
        ],
        mockup_name=reservation.mockup.name,
        student_name=full_name(student),
        student_email=student.email,
        training_center_name=center.name if center else None,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
    )


def notify_vm_ready(
    reservation: Reservation, vm_url: str, mockup_url: str
) -> None:
    """Notifica al alumno que su máquina virtual está lista."""
    student = reservation.student
    _safe_send(
        "acceso a VM",
        send_vm_ready_email,
        to=student.email,
        student_name=full_name(student),
        mockup_name=reservation.mockup.name,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
        vm_url=vm_url,
        mockup_url=mockup_url,
        locale=student.locale.value,
    )
