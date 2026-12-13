"""Orquestación de notificaciones por email.

Punto único para decidir *a quién* se notifica cada evento de dominio. El
bloque "best-effort" (nunca romper el flujo de negocio si el correo falla)
está centralizado aquí, de modo que los services solo emiten el evento.
"""

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import BackupRun, Gateway, Reservation, User
from app.queries import active_admins, full_name, teachers_of_center
from app.services.email_service import (
    send_backup_alert_email,
    send_gateway_alert_email,
    send_isard_status_email,
    send_password_reset_email,
    send_vm_failed_email,
    send_vm_problem_staff_email,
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


def notify_password_reset(to: str, reset_url: str, locale: str) -> None:
    """Envía el enlace de restablecimiento de contraseña.

    Se llama como tarea en segundo plano, después de responder a
    ``/auth/forgot-password``: ni un fallo ni un envío lento deben delatar
    que el correo está registrado.
    """
    _safe_send(
        "restablecimiento de contraseña",
        send_password_reset_email,
        to=to,
        reset_url=reset_url,
        locale=locale,
    )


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


# ── Máquinas virtuales de IsardVDI (worker) ──────────────────────────────────


def send_vm_access(reservation: Reservation, vm_url: str, mockup_url: str) -> None:
    """Envía al alumno el enlace de su máquina.

    A diferencia del resto, propaga los errores: el worker reintenta el envío
    y, si no lo consigue, avisa al profesorado y a la administración. El enlace
    es una credencial: solo viaja en este correo y no se registra.
    """
    student = reservation.student
    send_vm_ready_email(
        to=student.email,
        student_name=full_name(student),
        mockup_name=reservation.mockup.name,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
        vm_url=vm_url,
        mockup_url=mockup_url,
        locale=student.locale.value,
    )


def _notify_staff(
    db: Session, reservation: Reservation, kind: str, detail: str | None
) -> None:
    """Profesorado del centro de la maqueta (sin detalle técnico) y administración."""
    student = reservation.student
    common = {
        "kind": kind,
        "mockup_name": reservation.mockup.name,
        "student_name": full_name(student),
        "student_email": student.email,
        "starts_at": reservation.slot.starts_at,
        "ends_at": reservation.slot.ends_at,
    }
    recipients = [(t, None) for t in teachers_of_center(db, reservation.mockup.training_center_id)]
    recipients += [(a, detail) for a in active_admins(db)]
    for user, user_detail in recipients:
        _safe_send(
            f"incidencia VM ({kind})",
            send_vm_problem_staff_email,
            to=user.email,
            name=full_name(user),
            detail=user_detail,
            locale=user.locale.value,
            **common,
        )


def notify_vm_failed(db: Session, reservation: Reservation, detail: str | None) -> None:
    """La máquina de una reserva no se pudo preparar: alumno, profesorado y administración."""
    student = reservation.student
    _safe_send(
        "VM no disponible a alumno",
        send_vm_failed_email,
        to=student.email,
        student_name=full_name(student),
        mockup_name=reservation.mockup.name,
        starts_at=reservation.slot.starts_at,
        ends_at=reservation.slot.ends_at,
        locale=student.locale.value,
    )
    _notify_staff(db, reservation, "failed", detail)


def notify_vm_access_undelivered(
    db: Session, reservation: Reservation, detail: str | None
) -> None:
    """La máquina está lista pero no se pudo enviar el acceso al alumno."""
    _notify_staff(db, reservation, "undelivered", detail)


def notify_isard_status(
    db: Session, *, available: bool, since: datetime, detail: str | None = None
) -> None:
    """Avisa a la administración de una caída de IsardVDI o de su recuperación."""
    for admin in active_admins(db):
        _safe_send(
            "estado de IsardVDI",
            send_isard_status_email,
            to=admin.email,
            name=full_name(admin),
            available=available,
            since=since,
            detail=detail,
            locale=admin.locale.value,
        )


#: Avisos de gateways que solo recibe la administración.
ADMIN_ONLY_GATEWAY_ALERTS = ("config_failed", "manual_change")


def notify_gateway(
    db: Session, gateway: Gateway, kind: str, since: datetime | None, detail: str | None = None
) -> None:
    """Aviso de un gateway (ver ``gateway_alerts``).

    La administración recibe todos, con el detalle técnico. El profesorado del
    centro del gateway, los de conexión y túnel, en lenguaje sencillo y con qué
    comprobar; los fallos y cambios manuales de la configuración son solo para
    la administración.
    """
    base = settings.web_url.rstrip("/")
    mockup_name = gateway.mockup.name if gateway.mockup is not None else None
    recipients: list[tuple[User, bool]] = [(a, True) for a in active_admins(db)]
    if kind not in ADMIN_ONLY_GATEWAY_ALERTS and gateway.training_center_id:
        recipients += [(t, False) for t in teachers_of_center(db, gateway.training_center_id)]
    for user, is_admin in recipients:
        locale = user.locale.value
        page = "admin/gateways" if is_admin else "teacher/gateways"
        _safe_send(
            f"aviso de gateway ({kind})",
            send_gateway_alert_email,
            to=user.email,
            name=full_name(user),
            kind=kind,
            gateway_name=gateway.name,
            mockup_name=mockup_name,
            since=since,
            url=f"{base}/{locale.lower()}/{page}",
            detail=detail if is_admin else None,
            advice=not is_admin,
            locale=locale,
        )


def notify_backup(db: Session, kind: str, run: BackupRun) -> None:
    """Aviso de las copias de seguridad del servidor a la administración.

    ``kind``: ``failed`` (con el error) o ``recovered`` (la primera correcta
    tras un fallo). Ver ``backup_service``.
    """
    last_success = db.scalar(
        select(BackupRun.finished_at)
        .where(BackupRun.succeeded.is_(True))
        .order_by(BackupRun.finished_at.desc())
        .limit(1)
    )
    base = settings.web_url.rstrip("/")
    for admin in active_admins(db):
        locale = admin.locale.value
        _safe_send(
            f"aviso de copia de seguridad ({kind})",
            send_backup_alert_email,
            to=admin.email,
            name=full_name(admin),
            kind=kind,
            host=run.host,
            started_at=run.started_at,
            finished_at=run.finished_at,
            last_success_at=last_success,
            url=f"{base}/{locale.lower()}/admin/backups",
            error=run.error,
            locale=locale,
        )
