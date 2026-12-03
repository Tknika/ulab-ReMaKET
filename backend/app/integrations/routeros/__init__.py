"""Scripts de RouterOS (MikroTik) que ReMaKET genera para los gateways.

El gateway no expone ningún servicio: ejecuta estos scripts y llama a ReMaKET
por HTTPS. Las plantillas (``*.rsc``) usan marcadores ``{{NOMBRE}}`` en vez de
``$nombre`` porque ``$`` es la sintaxis de variables de RouterOS.
"""

import re
from importlib.resources import files

#: Versión del agente; el gateway la envía en cada heartbeat. Subirla cuando
#: cambie ``agent.rsc`` para saber qué gateways tienen una versión antigua.
AGENT_VERSION = 1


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


# Lo que se mete en una cadena del agente no puede romperla ni inyectar código.
# El secreto, además, viaja en una cabecera separada por comas (http-header-field).
_SAFE_URL = re.compile(r"^https?://[A-Za-z0-9.\-:\[\]/_~%]+$")
_SAFE_SECRET = re.compile(r"^[A-Za-z0-9_\-]{32,}$")


def fetch_options(api_url: str) -> str:
    """Opciones de ``/tool fetch`` para hablar con la API.

    RouterOS no valida el certificado si no se le pide; y si se le pide con una
    URL ``http://`` (solo en desarrollo), rechaza la petición.
    """
    return " check-certificate=yes" if api_url.startswith("https://") else ""


def render_agent(*, api_url: str, secret: str) -> str:
    """Script ``remaket-heartbeat`` con la URL de la API y el secreto del gateway."""
    api_url = api_url.rstrip("/")
    if not _SAFE_URL.match(api_url):
        raise ValueError(f"URL de la API no válida para RouterOS: {api_url!r}")
    if not _SAFE_SECRET.match(secret):
        raise ValueError("Secreto no válido para RouterOS")
    return (
        _template("agent.rsc")
        .replace("{{API_URL}}", api_url)
        .replace("{{FETCH_OPTIONS}}", fetch_options(api_url))
        .replace("{{SECRET}}", secret)
        .replace("{{AGENT_VERSION}}", str(AGENT_VERSION))
    )


def render_enrollment(*, api_url: str, secret: str, interval_seconds: int) -> str:
    """Script de alta: instala el agente y su ``scheduler`` y envía el primer estado."""
    agent = render_agent(api_url=api_url, secret=secret)
    # Los comentarios del agente no hacen falta dentro del gateway.
    body = "\n".join(line for line in agent.splitlines() if not line.startswith("#"))
    return (
        _template("enrollment.rsc")
        .replace("{{AGENT_SOURCE}}", quote(body))
        .replace("{{INTERVAL}}", str(int(interval_seconds)))
    )
