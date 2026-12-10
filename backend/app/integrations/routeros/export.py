"""El ``/export`` de un gateway: lo que se guarda como copia y cómo se compara.

``/export`` no incluye contraseñas ni claves privadas (RouterOS las oculta
salvo con ``show-sensitive``), pero sí el código de los scripts, y el alta
guarda el secreto del gateway en uno (``remaket-secret``). Por eso se quitan
los scripts y tareas programadas de ReMaKET (``remaket-*``) antes de guardar.
Son del agente y ReMaKET los vuelve a instalar.

El formato: una línea ``/sección`` y debajo sus entradas (``add …``,
``set …``). Una entrada larga sigue en la línea siguiente cuando acaba en
``\\``. La cabecera son comentarios (``#``) con la fecha, que cambia en cada
export, así que no cuenta al comparar.
"""

import hashlib
import re
from dataclasses import dataclass, field

#: Secciones que RouterOS cambia por su cuenta (p. ej. la 7.25 añade la entrada por
#: defecto de keymat-provider poco después de arrancar): se guardan en las copias,
#: pero no cuentan como cambios.
NOISY_SECTIONS = {"/system keymat-provider"}
#: Secciones de las que se quitan las entradas de ReMaKET.
_OWN_SECTIONS = {"/system script", "/system scheduler"}
_OWN_PREFIX = "remaket-"
#: ``atributo=valor``; un valor entre comillas se consume entero, así que lo que
#: parezca un atributo dentro del código de un script no cuenta.
_ATTRIBUTE = re.compile(r'([A-Za-z-]+)=("(?:\\.|[^"\\])*"|[^\s"]*)')
REDACTED = "[secreto]"


@dataclass
class _Section:
    header: str
    entries: list[list[str]] = field(default_factory=list)  # cada entrada, sus líneas físicas


def _continues(line: str) -> bool:
    trailing = len(line) - len(line.rstrip("\\"))
    return trailing % 2 == 1


def _parse(text: str) -> tuple[list[str], list[_Section]]:
    comments: list[str] = []
    sections: list[_Section] = []
    current: list[str] | None = None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if current is not None:
            current.append(line)
            if not _continues(line):
                current = None
            continue
        if not line:
            continue
        if line.startswith("#") and not sections:
            comments.append(line)
        elif line.startswith("/"):
            sections.append(_Section(line))
        elif sections:
            entry = [line]
            sections[-1].entries.append(entry)
            if _continues(line):
                current = entry
    return comments, sections


def _logical(entry: list[str]) -> str:
    """La entrada en una sola línea (sin los saltos de continuación)."""
    parts = [entry[0].rstrip("\\")] + [line.strip().rstrip("\\") for line in entry[1:]]
    return "".join(parts) if len(entry) > 1 else entry[0]


def _own(section: _Section, entry: list[str]) -> bool:
    if section.header not in _OWN_SECTIONS:
        return False
    return any(
        name == "name" and value.strip('"').startswith(_OWN_PREFIX)
        for name, value in _ATTRIBUTE.findall(_logical(entry))
    )


def clean(text: str, secret: str = "") -> str:
    """El export sin lo de ReMaKET (y, por si acaso, sin el secreto)."""
    comments, sections = _parse(text)
    out = list(comments)
    for section in sections:
        entries = [e for e in section.entries if not _own(section, e)]
        if not entries and section.entries:
            continue  # sección que solo tenía lo de ReMaKET
        out.append(section.header)
        for entry in entries:
            out.extend(entry)
    result = "\n".join(out) + "\n"
    return result.replace(secret, REDACTED) if secret else result


def _entries(text: str) -> dict[str, list[str]]:
    _, sections = _parse(text)
    by_section: dict[str, list[str]] = {}
    for section in sections:
        by_section.setdefault(section.header, []).extend(_logical(e) for e in section.entries)
    return by_section


def digest(text: str) -> str:
    """Resumen de la configuración, sin la cabecera de comentarios."""
    canonical = "\n".join(
        f"{header}\n" + "\n".join(entries) for header, entries in _entries(text).items()
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def changed_sections(old: str, new: str) -> list[str]:
    """Secciones cuyo contenido cambia de una copia a otra, en orden (sin las que cambia RouterOS)."""
    before, after = _entries(old), _entries(new)
    headers = list(dict.fromkeys([*before, *after]))
    return [h for h in headers if before.get(h) != after.get(h) and h not in NOISY_SECTIONS]
