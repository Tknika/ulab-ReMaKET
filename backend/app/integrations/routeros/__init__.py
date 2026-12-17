"""Scripts de RouterOS (MikroTik) que ReMaKET genera para los gateways.

El gateway no expone ningún servicio: ejecuta estos scripts y llama a ReMaKET
por HTTPS. Las plantillas (``*.rsc``) usan marcadores ``{{NOMBRE}}`` en vez de
``$nombre`` porque ``$`` es la sintaxis de variables de RouterOS.

- ``enrollment.rsc``: alta del gateway; guarda su secreto e instala el agente.
- ``agent.rsc``: el agente (heartbeat, aplicación segura de la configuración y acciones).
- ``config.py``: la configuración completa del gateway (túnel, NAT, cortafuegos).
- ``export.py``: el ``/export`` del gateway (copias de la configuración).
"""

import re
from importlib.resources import files

#: Versión del agente; el gateway la envía en cada heartbeat. La configuración
#: reinstala el agente, así que los gateways se actualizan solos. Subirla cuando
#: un cambio de ``agent.rsc`` obligue a ReMaKET a distinguir los gateways que
#: aún no lo tienen (la lista los marca como *Agente antiguo*).
#: v2: comprueba el endpoint de IsardVDI (DNS y ping) para el diagnóstico del túnel.
AGENT_VERSION = 2


def _template(name: str) -> str:
    return files(__package__).joinpath(name).read_text(encoding="utf-8")


def quote(value: str) -> str:
    """Escapa un texto para meterlo entre comillas dobles en RouterOS."""
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("?", "\\?")
        .replace("\r", "")
        .replace("\n", "\\n")
    )


# Lo que se mete en una cadena de RouterOS no puede romperla ni inyectar código.
# El secreto, además, viaja en una cabecera separada por comas (http-header-field).
_SAFE_URL = re.compile(r"^https?://[A-Za-z0-9.\-:\[\]/_~%]+$")
_SAFE_SECRET = re.compile(r"^[A-Za-z0-9_\-]{32,}$")


def _check_url(api_url: str) -> str:
    api_url = api_url.rstrip("/")
    if not _SAFE_URL.match(api_url):
        raise ValueError(f"URL de la API no válida para RouterOS: {api_url!r}")
    return api_url


def fetch_options(api_url: str) -> str:
    """Opciones de ``/tool fetch`` para hablar con la API.

    RouterOS no valida el certificado si no se le pide; y si se le pide con una
    URL ``http://`` (solo en desarrollo), rechaza la petición.
    """
    return " check-certificate=yes" if api_url.startswith("https://") else ""


def render_agent(*, api_url: str) -> str:
    """Script ``remaket-heartbeat`` (no lleva el secreto: está en ``remaket-secret``)."""
    return (
        _template("agent.rsc")
        .replace("{{API_URL}}", _check_url(api_url))
        .replace("{{FETCH_OPTIONS}}", fetch_options(api_url))
        .replace("{{AGENT_VERSION}}", str(AGENT_VERSION))
    )


def agent_source(*, api_url: str) -> str:
    """El agente sin comentarios, escapado para ``source="..."``."""
    agent = render_agent(api_url=api_url)
    return quote("\n".join(line for line in agent.splitlines() if not line.startswith("#")))


def render_enrollment(*, api_url: str, secret: str, interval_seconds: int) -> str:
    """Script de alta: guarda el secreto, instala el agente y su ``scheduler`` y envía el primer estado."""
    if not _SAFE_SECRET.match(secret):
        raise ValueError("Secreto no válido para RouterOS")
    return (
        _template("enrollment.rsc")
        .replace("{{SECRET}}", secret)
        .replace("{{AGENT_SOURCE}}", agent_source(api_url=api_url))
        .replace("{{INTERVAL}}", str(int(interval_seconds)))
    )
