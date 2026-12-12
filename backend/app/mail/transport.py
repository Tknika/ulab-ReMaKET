"""Transporte SMTP y utilidades de iCalendar.

Único punto del backend que abre una conexión SMTP. El resto de módulos
construyen el mensaje y delegan aquí el envío.
"""

import smtplib
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from collections.abc import Iterator

from app.config import settings


class _DeadlineSMTP(smtplib.SMTP):
    """``smtplib.SMTP`` con un plazo para toda la conversación.

    El ``timeout`` de ``smtplib`` se aplica a cada operación del socket por
    separado: un relay que tarda en contestar a cada orden (saturado,
    *tarpitting*) alargaría el envío tantas veces como órdenes hay (EHLO,
    STARTTLS, LOGIN, MAIL, RCPT, DATA…). Aquí cada envío y cada respuesta,
    incluido el saludo TLS, usan como timeout el tiempo que queda hasta el
    plazo, que empieza al abrir la conexión. Vencido, lanza ``TimeoutError``.
    """

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self._deadline = time.monotonic() + timeout
        super().__init__(host, port, timeout=timeout)

    def _arm(self) -> None:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("El servidor SMTP no ha completado el envío a tiempo")
        if self.sock is not None:
            self.sock.settimeout(remaining)

    def send(self, s: bytes | str) -> None:
        self._arm()
        super().send(s)

    def getreply(self) -> tuple[int, bytes]:
        self._arm()
        return super().getreply()


@contextmanager
def smtp_connection() -> Iterator[smtplib.SMTP]:
    """Abre una conexión SMTP aplicando TLS y autenticación si procede.

    Toda la conversación tiene un plazo de ``SMTP_TIMEOUT_SECONDS``: un relay
    que no responde hace fallar el envío en lugar de bloquear la petición de la
    API o el ciclo del worker que lo envía.
    """
    server = _DeadlineSMTP(
        settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds
    )
    try:
        server.ehlo()
        if settings.smtp_port == 587:
            server.starttls()
            server.ehlo()
        if settings.smtp_user and settings.smtp_pass:
            server.login(settings.smtp_user, settings.smtp_pass)
        yield server
    except BaseException:
        # Sin QUIT: con el servidor colgado volvería a esperar.
        server.close()
        raise
    try:
        server.quit()
    except (smtplib.SMTPException, OSError):
        # El mensaje ya está entregado: un QUIT fallido no es un fallo de envío
        # (si lo fuera, el worker reenviaría el correo).
        server.close()


def build_message(to: str, subject: str, body_html: str) -> MIMEMultipart:
    """Construye un mensaje HTML simple."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.attach(MIMEText(body_html, "html", "utf-8"))
    return msg


def deliver(msg: MIMEMultipart, to: str) -> None:
    """Envía un mensaje ya construido por SMTP."""
    with smtp_connection() as server:
        server.sendmail(settings.smtp_from, [to], msg.as_string())


def _ics_dt(dt: datetime) -> str:
    """Formatea datetime como cadena UTC para iCalendar."""
    utc = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return utc.strftime("%Y%m%dT%H%M%SZ")


def build_ics(
    reservation_id: str, mockup_name: str, starts_at: datetime, ends_at: datetime
) -> str:
    """Genera iCalendar compatible con Google Calendar, Outlook y Apple Calendar."""
    now = datetime.now(timezone.utc)
    # Escape special characters in summary per RFC 5545
    safe_name = mockup_name.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//Remaket//Remaket//ES\r\n"
        "METHOD:REQUEST\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{reservation_id}@remaket.local\r\n"
        f"DTSTAMP:{_ics_dt(now)}\r\n"
        f"DTSTART:{_ics_dt(starts_at)}\r\n"
        f"DTEND:{_ics_dt(ends_at)}\r\n"
        f"SUMMARY:Reserva – {safe_name}\r\n"
        "STATUS:CONFIRMED\r\n"
        "BEGIN:VALARM\r\n"
        "TRIGGER:-PT30M\r\n"
        "ACTION:DISPLAY\r\n"
        "DESCRIPTION:Recordatorio de tu reserva en Remaket\r\n"
        "END:VALARM\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )


def attach_ics(msg: MIMEMultipart, ics_content: str, filename: str = "invite.ics") -> None:
    """Adjunta un .ics a un mensaje."""
    part = MIMEBase("text", "calendar")
    part.replace_header(
        "Content-Type",
        f'text/calendar; charset="utf-8"; method=REQUEST; name="{filename}"',
    )
    part.set_payload(ics_content.encode("utf-8"))
    part.add_header("Content-Disposition", "attachment", filename=filename)
    msg.attach(part)


def build_message_with_ics(
    to: str, subject: str, body_html: str, ics_content: str
) -> MIMEMultipart:
    """Construye un mensaje HTML con un adjunto .ics."""
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.attach(MIMEText(body_html, "html", "utf-8"))
    attach_ics(msg, ics_content)
    return msg
