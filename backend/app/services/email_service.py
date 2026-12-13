"""Plantillas de correo del sistema.

El transporte SMTP y las piezas HTML comunes viven en `app.mail`; aquí solo
se compone el contenido de cada mensaje.
"""

from datetime import datetime
from html import escape

from app.mail.layout import (
    COLOR_DANGER,
    COLOR_SUCCESS,
    button,
    center_row,
    format_madrid,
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
    get_backup_alert,
    get_cancellation_to_student,
    get_cancellation_to_teachers,
    get_gateway_alert,
    get_isard_status_admin,
    get_password_reset,
    get_reservation_confirmation,
    get_teacher_new_reservation,
    get_vm_failed_student,
    get_vm_problem_staff,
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
            note(s["closing_note"]),
            small_note(s["footer_note"]),
        ]
    )
    send_email(
        to, s["subject"].format(mockup_name=mockup_name), html_page(content)
    )


def send_vm_failed_email(
    to: str,
    student_name: str,
    mockup_name: str,
    starts_at: datetime,
    ends_at: datetime,
    locale: str = "ES",
) -> None:
    """Avisa al alumno de que su máquina no se ha podido preparar (sin detalles técnicos)."""
    s = get_vm_failed_student(locale)
    start_row, end_row = schedule_rows(s["start"], s["end"], starts_at, ends_at, locale)
    content = "\n".join(
        [
            heading(s["heading"], color=COLOR_DANGER),
            f"      <p>{s['hello'].format(student_name=student_name)}</p>",
            f"      <p>{s['body'].format(mockup_name=mockup_name)}</p>",
            table(start_row, end_row),
        ]
    )
    send_email(to, s["subject"].format(mockup_name=mockup_name), html_page(content))


def send_vm_problem_staff_email(
    to: str,
    name: str,
    kind: str,
    mockup_name: str,
    student_name: str,
    student_email: str,
    starts_at: datetime,
    ends_at: datetime,
    detail: str | None = None,
    locale: str = "ES",
) -> None:
    """Avisa al profesorado o a la administración de una incidencia con una máquina.

    ``kind`` es ``failed`` (no se pudo preparar) o ``undelivered`` (no se pudo
    enviar el acceso). ``detail`` (el error técnico) solo se incluye para la
    administración.
    """
    s = get_vm_problem_staff(locale)
    start_row, end_row = schedule_rows(s["start"], s["end"], starts_at, ends_at, locale)
    content = "\n".join(
        [
            heading(s[f"heading_{kind}"], color=COLOR_DANGER),
            f"      <p>{s['hello'].format(name=name)}</p>",
            f"      <p>{s[f'body_{kind}'].format(mockup_name=mockup_name)}</p>",
            table(
                row(s["student_label"], student_name),
                row_mailto(s["email_label"], student_email),
                start_row,
                end_row,
                row(s["reason_label"], escape(detail)) if detail else "",
            ),
        ]
    )
    send_email(to, s[f"subject_{kind}"].format(mockup_name=mockup_name), html_page(content))


def send_isard_status_email(
    to: str,
    name: str,
    available: bool,
    since: datetime,
    detail: str | None = None,
    locale: str = "ES",
) -> None:
    """Avisa a la administración de que IsardVDI ha caído o se ha recuperado."""
    s = get_isard_status_admin(locale)
    state = "up" if available else "down"
    content = "\n".join(
        [
            heading(s[f"heading_{state}"], color=COLOR_SUCCESS if available else COLOR_DANGER),
            f"      <p>{s['hello'].format(name=name)}</p>",
            f"      <p>{s[f'body_{state}'].format(since=format_madrid(since, locale))}</p>",
            table(row(s["reason_label"], escape(detail))) if detail else "",
        ]
    )
    send_email(to, s[f"subject_{state}"], html_page(content))


def send_gateway_alert_email(
    to: str,
    name: str,
    kind: str,
    gateway_name: str,
    mockup_name: str | None,
    since: datetime | None,
    url: str,
    detail: str | None = None,
    advice: bool = False,
    locale: str = "ES",
) -> None:
    """Aviso de un gateway: ``kind`` en offline, online, tunnel_down, tunnel_up, config_failed, manual_change.

    ``advice`` añade qué comprobar (para el profesorado); ``detail``, el dato
    técnico (para la administración).
    """
    s = get_gateway_alert(locale)
    good = kind in ("online", "tunnel_up")
    values = {
        "name": escape(name),
        "gateway_name": escape(gateway_name),
        "mockup_name": escape(mockup_name or gateway_name),
        "since": format_madrid(since, locale) if since else "—",
    }
    rows = [row(s["gateway_label"], escape(gateway_name))]
    if mockup_name:
        rows.append(row(s["mockup_label"], escape(mockup_name)))
    if since:
        rows.append(row(s["since_label"], format_madrid(since, locale)))
    if detail:
        rows.append(row(s["detail_label"], escape(detail)))
    check = s.get(f"check_{kind}") if advice else None
    content = "\n".join(
        [
            heading(s[f"heading_{kind}"], color=COLOR_SUCCESS if good else COLOR_DANGER),
            f"      <p>{s['hello'].format(**values)}</p>",
            f"      <p>{s[f'body_{kind}'].format(**values)}</p>",
            table(*rows),
            note(check) if check else "",
            button(url, s["open"]),
        ]
    )
    send_email(to, s[f"subject_{kind}"].format(**{**values, "mockup_name": mockup_name or gateway_name}),
               html_page(content))


def send_backup_alert_email(
    to: str,
    name: str,
    kind: str,
    host: str | None,
    started_at: datetime,
    finished_at: datetime,
    last_success_at: datetime | None,
    url: str,
    error: str | None = None,
    locale: str = "ES",
) -> None:
    """Aviso de las copias de seguridad del servidor: ``kind`` en failed, recovered."""
    s = get_backup_alert(locale)
    failed = kind == "failed"
    values = {
        "name": escape(name),
        "started": format_madrid(started_at, locale),
        "finished": format_madrid(finished_at, locale),
    }
    rows = []
    if host:
        rows.append(row(s["host_label"], escape(host)))
    if failed:
        rows.append(
            row(s["last_success_label"], format_madrid(last_success_at, locale) if last_success_at else s["never"])
        )
    error_block = (
        f'      <pre style="white-space: pre-wrap; word-break: break-word; font-size: 0.8rem; '
        f'background: #f3f4f6; padding: 0.75rem; border-radius: 6px;">{escape(error)}</pre>'
        if failed and error
        else ""
    )
    content = "\n".join(
        [
            heading(s[f"heading_{kind}"], color=COLOR_DANGER if failed else COLOR_SUCCESS),
            f"      <p>{s['hello'].format(**values)}</p>",
            f"      <p>{s[f'body_{kind}'].format(**values)}</p>",
            table(*rows) if rows else "",
            f"      <p><strong>{s['error_label']}</strong></p>" if error_block else "",
            error_block,
            note(s["check"]) if failed else "",
            button(url, s["open"]),
        ]
    )
    send_email(to, s[f"subject_{kind}"], html_page(content))
