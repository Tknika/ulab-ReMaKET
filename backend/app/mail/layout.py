"""Plantillas y piezas HTML compartidas por los correos.

Evita repetir el esqueleto `<html><body>` y las filas de tabla de detalles
en cada plantilla de `email_service`.
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

MADRID_TZ = ZoneInfo("Europe/Madrid")

#: Colores de los encabezados según el tipo de mensaje.
COLOR_PRIMARY = "#4f46e5"
COLOR_DANGER = "#dc2626"
COLOR_SUCCESS = "#16a34a"

_AT_WORD: dict[str, str] = {"ES": "a las", "EU": "orduetan", "EN": "at"}


def format_madrid(dt: datetime, locale: str = "ES") -> str:
    """Formatea un datetime en hora de Madrid con la preposición del idioma."""
    local = (
        dt.astimezone(MADRID_TZ)
        if dt.tzinfo
        else dt.replace(tzinfo=timezone.utc).astimezone(MADRID_TZ)
    )
    at = _AT_WORD.get(locale.upper(), "a las")
    return local.strftime(f"%d/%m/%Y {at} %H:%M")


def html_page(content: str, *, max_width: str = "560px") -> str:
    """Envuelve el contenido en el esqueleto HTML común."""
    return f"""
    <html><body style="font-family: sans-serif; color: #1e1b4b; max-width: {max_width}; margin: 0 auto;">
{content}
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 2rem 0;" />
      <p style="color: #9ca3af; font-size: 0.75rem;">Remaket</p>
    </body></html>
    """


def table(*rows: str) -> str:
    """Tabla de detalles con el estilo común."""
    body = "\n".join(rows)
    return f"""
      <table style="border-collapse: collapse; width: 100%; margin: 1.5rem 0;">
{body}
      </table>
    """


def row(label: str, value: str) -> str:
    """Fila `label: value` de la tabla de detalles."""
    return (
        "        <tr>\n"
        f'          <td style="padding: 0.5rem 1rem 0.5rem 0; color: #6b7280; font-size: 0.875rem;">{label}</td>\n'
        f'          <td style="padding: 0.5rem 0; font-weight: 600;">{value}</td>\n'
        "        </tr>"
    )


def row_link(label: str, href: str, text: str | None = None) -> str:
    """Fila de tabla cuyo valor es un enlace."""
    return (
        "        <tr>\n"
        f'          <td style="padding: 0.5rem 1rem 0.5rem 0; color: #6b7280; font-size: 0.875rem; vertical-align: top;">{label}</td>\n'
        "          <td style=\"padding: 0.5rem 0;\">\n"
        f'            <a href="{href}" style="color: {COLOR_PRIMARY}; word-break: break-all;">{text or href}</a>\n'
        "          </td>\n"
        "        </tr>"
    )


def row_mailto(label: str, email: str) -> str:
    """Fila de tabla cuyo valor es un enlace mailto."""
    return (
        "        <tr>\n"
        f'          <td style="padding: 0.5rem 1rem 0.5rem 0; color: #6b7280; font-size: 0.875rem;">{label}</td>\n'
        "          <td style=\"padding: 0.5rem 0;\">\n"
        f'            <a href="mailto:{email}" style="color: {COLOR_PRIMARY};">{email}</a>\n'
        "          </td>\n"
        "        </tr>"
    )


def center_row(label: str, training_center_name: str | None) -> str:
    """Fila de centro, omitida si no hay centro."""
    if not training_center_name:
        return ""
    return row(label, training_center_name)


def schedule_rows(
    start_label: str, end_label: str, starts_at: datetime, ends_at: datetime, locale: str
) -> tuple[str, str]:
    """Filas de inicio y fin en hora de Madrid."""
    return (
        row(start_label, format_madrid(starts_at, locale)),
        row(end_label, format_madrid(ends_at, locale)),
    )


def button(href: str, text: str, *, color: str = COLOR_PRIMARY) -> str:
    """Botón HTML de acción."""
    return f"""
      <p style="margin: 2rem 0;">
        <a href="{href}"
           style="background: {color}; color: white; padding: 0.75rem 1.5rem;
                  border-radius: 0.5rem; text-decoration: none; font-weight: 600;">
          {text}
        </a>
      </p>"""


def heading(text: str, *, color: str = COLOR_PRIMARY) -> str:
    """Encabezado principal del correo."""
    return f'      <h2 style="color: {color};">{text}</h2>'


def note(text: str) -> str:
    """Nota secundaria en gris."""
    return f'      <p style="color: #374151; font-size: 0.9rem;">{text}</p>'


def small_note(text: str) -> str:
    """Nota pequeña en gris."""
    return f'      <p style="color: #6b7280; font-size: 0.875rem;">{text}</p>'
