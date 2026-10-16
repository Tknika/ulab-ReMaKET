"""Plantillas de correo del sistema.

El transporte SMTP y las piezas HTML comunes viven en `app.mail`; aquí solo
se compone el contenido de cada mensaje.
"""

from datetime import datetime

from app.mail.layout import (
    COLOR_DANGER,
    COLOR_SUCCESS,
    button,
    center_row,
    heading,
    html_page,
    note,
    row,
    row_link,
    row_mailto,
    schedule_rows,
    small_note,
    table,
)
from app.mail.transport import (
    build_ics,
    build_message,
    build_message_with_ics,
    deliver,
)
from app.services.email_translations import (
    get_cancellation_to_student,
    get_cancellation_to_teachers,
    get_password_reset,
    get_reservation_confirmation,
    get_teacher_new_reservation,
    get_vm_ready,
)


def send_email(to: str, subject: str, body_html: str) -> None:
    """Envía un correo usando la configuración SMTP del settings."""
    deliver(build_message(to, subject, body_html), to)


def send_reservation_confirmation_email(
    to: str,
    student_name: str,
    mockup_name: str,
    starts_at: datetime,
    ends_at: datetime,
    reservation_id: str,
    locale: str = "ES",
) -> None:
    """Envía confirmación de reserva con adjunto .ics compatible con los calendarios más comunes."""
    s = get_reservation_confirmation(locale)

    start_row, end_row = schedule_rows(
        s["start"], s["end"], starts_at, ends_at, locale
    )
    content = "\n".join(
        [
            heading(s["heading"]),
            f"      <p>{s['hello'].format(student_name=student_name)}</p>",
            f"      <p>{s['body'].format(mockup_name=mockup_name)}</p>",
            table(start_row, end_row),
            note(s["ics_note"]),
            small_note(f"Remaket · {s['reservation_id_label']}: {reservation_id}"),
        ]
    )
    body_html = html_page(content)

    msg = build_message_with_ics(
        to,
        s["subject"].format(mockup_name=mockup_name),
        body_html,
        build_ics(reservation_id, mockup_name, starts_at, ends_at),
    )
    deliver(msg, to)


def send_cancellation_notification_to_teachers(
    teachers: list[tuple[str, str, str]],  # list of (email, name, locale)
    mockup_name: str,
    student_name: str,
    student_email: str,
    training_center_name: str | None,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    """Notifica a los profesores cuando un alumno cancela una reserva."""
    for email, _name, locale in teachers:
        s = get_cancellation_to_teachers(locale)
        start_row, end_row = schedule_rows(
            s["start"], s["end"], starts_at, ends_at, locale
        )
        content = "\n".join(
            [
                heading(s["heading"], color=COLOR_DANGER),
                f"      <p>{s['body'].format(student_name=student_name, mockup_name=mockup_name)}</p>",
                table(
                    row(s["student_label"], student_name),
                    row_mailto(s["email_label"], student_email),
                    center_row(s["center_label"], training_center_name),
                    start_row,
                    end_row,
                ),
            ]
        )
        send_email(
            email,
            s["subject"].format(mockup_name=mockup_name),
            html_page(content),
        )


def send_cancellation_notification_to_student(
    to: str,
    student_name: str,
    mockup_name: str,
    starts_at: datetime,
    ends_at: datetime,
    reason: str | None,
    locale: str = "ES",
) -> None:
    """Notifica al alumno que un profesor ha cancelado su reserva."""
    s = get_cancellation_to_student(locale)

    reason_block = (
        f"""
        <p style="background: #fef2f2; border-left: 4px solid #dc2626; padding: 0.75rem 1rem;
                  color: #7f1d1d; border-radius: 0.25rem; margin: 1rem 0;">
          <strong>{s["reason_label"]}:</strong> {reason}
        </p>"""
        if reason
        else ""
    )

    start_row, end_row = schedule_rows(
        s["start"], s["end"], starts_at, ends_at, locale
    )
    content = "\n".join(
        [
            heading(s["heading"], color=COLOR_DANGER),
            f"      <p>{s['hello'].format(student_name=student_name)}</p>",
            f"      <p>{s['body'].format(mockup_name=mockup_name)}</p>",
            reason_block,
            table(start_row, end_row),
        ]
    )
    send_email(
        to, s["subject"].format(mockup_name=mockup_name), html_page(content)
    )


def send_teacher_notification_email(
    to: str,
    teacher_name: str,
    mockup_name: str,
    student_name: str,
    student_email: str,
    training_center_name: str | None,
    starts_at: datetime,
    ends_at: datetime,
    locale: str = "ES",
) -> None:
    """Notifica al profesor cuando alguien hace una reserva en su maqueta."""
    s = get_teacher_new_reservation(locale)

    start_row, end_row = schedule_rows(
        s["start"], s["end"], starts_at, ends_at, locale
    )
    content = "\n".join(
        [
            heading(s["heading"]),
            f"      <p>{s['hello'].format(teacher_name=teacher_name)}</p>",
            f"      <p>{s['body'].format(mockup_name=mockup_name)}</p>",
            table(
                row(s["student_label"], student_name),
                row_mailto(s["email_label"], student_email),
                center_row(s["center_label"], training_center_name),
                start_row,
                end_row,
            ),
        ]
    )
    send_email(
        to, s["subject"].format(mockup_name=mockup_name), html_page(content)
    )


def send_password_reset_email(to: str, reset_url: str, locale: str = "ES") -> None:
    """Envía el correo de restablecimiento de contraseña."""
    s = get_password_reset(locale)
    content = "\n".join(
        [
            heading(s["heading"]),
            f"      <p>{s['body1']}</p>",
            f"      <p>{s['body2']}</p>",
            button(reset_url, s["button"]),
            small_note(s["disclaimer"]),
            small_note(f"Remaket — {reset_url}"),
        ]
    )
    send_email(to, s["subject"], html_page(content, max_width="520px"))


def send_vm_ready_email(
    to: str,
    student_name: str,
    mockup_name: str,
    starts_at: datetime,
    ends_at: datetime,
    vm_url: str,
    mockup_url: str,
    locale: str = "ES",
) -> None:
    """Notifica al alumno que su sesión va a comenzar e incluye la URL de la VM."""
    s = get_vm_ready(locale)

    start_row, end_row = schedule_rows(
        s["start"], s["end"], starts_at, ends_at, locale
    )
    content = "\n".join(
        [
            heading(s["heading"], color=COLOR_SUCCESS),
            f"      <p>{s['hello'].format(student_name=student_name)}</p>",
            f"      <p>{s['body'].format(mockup_name=mockup_name)}</p>",
            table(
                row(s["mockup_label"], mockup_name),
                start_row,
                end_row,
                row_link(s["vm_label"], vm_url),
                row_link(s["info_label"], mockup_url),
            ),
            button(vm_url, s["button"], color=COLOR_SUCCESS),
            small_note(s["footer_note"]),
        ]
    )
    send_email(
        to, s["subject"].format(mockup_name=mockup_name), html_page(content)
    )
