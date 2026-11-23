"""Errores de la integración con IsardVDI.

``retryable`` indica si tiene sentido reintentar la operación más tarde. Los
mensajes nunca incluyen tokens ni contraseñas.
"""


class IsardError(Exception):
    retryable = False


class IsardUnavailable(IsardError):
    """IsardVDI no responde o devuelve un error de servidor (5xx)."""

    retryable = True


class IsardAuthError(IsardError):
    """Credenciales rechazadas. Reintentable: puede corregirse la configuración."""

    retryable = True


#: Fallos que afectan a toda la integración y no a una máquina concreta: ante
#: ellos el worker aborta el ciclo en vez de reintentar fila a fila.
GLOBAL_FAILURES = (IsardUnavailable, IsardAuthError)


# Rechazos 4xx que son pasajeros: límite de peticiones o cuota llena (IsardVDI
# responde 428 cuando se supera una cuota). Se reintentan.
_TRANSIENT_STATUS = frozenset({408, 425, 428, 429})


class IsardRequestError(IsardError):
    """IsardVDI rechazó la petición (4xx)."""

    def __init__(self, status_code: int, code: str, detail: str = "") -> None:
        super().__init__(f"IsardVDI {status_code} {code}")
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.retryable = status_code in _TRANSIENT_STATUS or "quota" in code.lower()


class IsardNotFound(IsardRequestError):
    pass


class IsardConflict(IsardRequestError):
    pass
