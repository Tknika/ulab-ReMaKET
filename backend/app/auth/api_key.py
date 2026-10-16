import hmac
import time
from typing import Annotated

from fastapi import Header, HTTPException

from app.config import settings

# Máxima diferencia de reloj permitida entre cliente y servidor (segundos)
_MAX_CLOCK_SKEW = 300  # 5 minutos


def verify_server_api_key(
    x_api_key: Annotated[str, Header(description="Clave API del servidor cliente")],
    x_timestamp: Annotated[str, Header(description="Unix timestamp UTC del momento de la petición")],
) -> None:
    """
    Autentica peticiones servidor-a-servidor mediante:
    1. Comparación en tiempo constante de la API key (previene timing attacks).
    2. Validación del timestamp para rechazar replays (ventana ±5 min).
    Requiere HTTPS en producción para proteger la clave en tránsito.
    """
    # 1. Validar timestamp
    try:
        ts = int(x_timestamp)
    except ValueError:
        raise HTTPException(status_code=401, detail="X-Timestamp inválido")

    if abs(time.time() - ts) > _MAX_CLOCK_SKEW:
        raise HTTPException(
            status_code=401,
            detail="Timestamp caducado: sincroniza el reloj del servidor cliente (NTP)",
        )

    # 2. Comparar la API key en tiempo constante
    if not hmac.compare_digest(x_api_key, settings.server_api_key):
        raise HTTPException(status_code=401, detail="API key inválida")
