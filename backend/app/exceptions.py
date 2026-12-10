"""Excepciones de dominio.

Permiten que la capa de servicios exprese errores de negocio sin depender
de FastAPI. `main.py` registra los handlers que las traducen a respuestas
HTTP, de modo que los services quedan desacoplados del transporte.
"""


class DomainError(Exception):
    """Base de todos los errores de dominio."""

    status_code: int = 400

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class ValidationError(DomainError):
    status_code = 400


class UnauthorizedError(DomainError):
    status_code = 401


class PayloadTooLargeError(DomainError):
    status_code = 413


class UnsupportedMediaTypeError(DomainError):
    status_code = 415


class StorageError(DomainError):
    status_code = 500


class ServiceUnavailableError(DomainError):
    """Falta configuración del servidor para atender la petición."""

    status_code = 503
