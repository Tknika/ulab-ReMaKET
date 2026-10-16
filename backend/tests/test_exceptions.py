"""Tests de las excepciones de dominio y su traducción a HTTP (Fase 1)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.exceptions import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)


class TestDomainErrorHierarchy:
    @pytest.mark.parametrize(
        ("exc_class", "expected_status"),
        [
            (NotFoundError, 404),
            (ForbiddenError, 403),
            (ConflictError, 409),
            (ValidationError, 400),
            (UnauthorizedError, 401),
        ],
    )
    def test_cada_error_define_su_status_code(self, exc_class, expected_status) -> None:
        assert exc_class.status_code == expected_status

    @pytest.mark.parametrize(
        "exc_class",
        [NotFoundError, ForbiddenError, ConflictError, ValidationError, UnauthorizedError],
    )
    def test_todos_derivan_de_domain_error(self, exc_class) -> None:
        assert issubclass(exc_class, DomainError)

    def test_domain_error_base_es_400(self) -> None:
        assert DomainError.status_code == 400

    def test_conserva_el_detail(self) -> None:
        error = NotFoundError("Usuario no encontrado")
        assert error.detail == "Usuario no encontrado"
        assert str(error) == "Usuario no encontrado"


class TestDomainErrorHandler:
    """El handler real vive en `app.main`, así que lo registramos aquí también
    sobre una app de prueba para verificarlo de forma aislada."""

    @pytest.fixture()
    def error_client(self) -> TestClient:
        from fastapi.responses import JSONResponse
        from starlette.requests import Request

        test_app = FastAPI()

        @test_app.exception_handler(DomainError)
        async def _handler(_request: Request, exc: DomainError) -> JSONResponse:
            return JSONResponse(
                status_code=exc.status_code, content={"detail": exc.detail}
            )

        @test_app.get("/not-found")
        def _not_found() -> None:
            raise NotFoundError("Recurso no encontrado")

        @test_app.get("/conflict")
        def _conflict() -> None:
            raise ConflictError("Ya existe")

        return TestClient(test_app, raise_server_exceptions=False)

    def test_traduce_notfound_a_404(self, error_client: TestClient) -> None:
        response = error_client.get("/not-found")
        assert response.status_code == 404
        assert response.json() == {"detail": "Recurso no encontrado"}

    def test_traduce_conflict_a_409(self, error_client: TestClient) -> None:
        response = error_client.get("/conflict")
        assert response.status_code == 409
        assert response.json() == {"detail": "Ya existe"}


class TestMainRegistersHandler:
    def test_main_exporta_handler_de_domain_error(self) -> None:
        from app.main import app

        assert DomainError in app.exception_handlers
