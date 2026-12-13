"""Tests de integración de los endpoints de autenticación.

Cubren el refactor de Fase 1: `forgot_password` delegado en el service y los
validadores compartidos de email/contraseña.
"""

import asyncio
import json
import logging
import smtplib
import threading
from collections.abc import Generator
from datetime import UTC

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.main import app
from app.models import User
from app.models.enums import Role
from app.services import notifications
from app.services.auth_service import request_password_reset

VALID_PASSWORD = "ChangeMe123!"


class TestLogin:
    def test_login_correcto_devuelve_token_y_usuario(
        self, client: TestClient, db_session: Session, make_user
    ) -> None:
        make_user(email="admin@remaket.local", role=Role.ADMIN, password=VALID_PASSWORD)
        response = client.post(
            "/auth/login",
            json={"email": "admin@remaket.local", "password": VALID_PASSWORD},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["access_token"]
        assert body["user"]["email"] == "admin@remaket.local"
        assert body["user"]["role"] == "ADMIN"

    def test_login_acepta_email_con_mayusculas_y_espacios(
        self, client: TestClient, make_user
    ) -> None:
        make_user(email="admin@remaket.local", role=Role.ADMIN, password=VALID_PASSWORD)
        response = client.post(
            "/auth/login",
            json={"email": "  ADMIN@Remaket.LOCAL ", "password": VALID_PASSWORD},
        )
        assert response.status_code == 200

    def test_login_con_password_incorrecta_devuelve_401(
        self, client: TestClient, make_user
    ) -> None:
        make_user(email="admin@remaket.local", role=Role.ADMIN, password=VALID_PASSWORD)
        response = client.post(
            "/auth/login",
            json={"email": "admin@remaket.local", "password": "OtraPassword1!"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Credenciales no válidas"

    def test_login_de_usuario_inactivo_devuelve_401(
        self, client: TestClient, make_user
    ) -> None:
        make_user(
            email="inactivo@remaket.local",
            role=Role.STUDENT,
            password=VALID_PASSWORD,
            is_active=False,
        )
        response = client.post(
            "/auth/login",
            json={"email": "inactivo@remaket.local", "password": VALID_PASSWORD},
        )
        assert response.status_code == 401

    def test_login_con_email_invalido_devuelve_422(self, client: TestClient) -> None:
        response = client.post(
            "/auth/login", json={"email": "no-es-email", "password": VALID_PASSWORD}
        )
        assert response.status_code == 422


class TestForgotPassword:
    def test_email_registrado_devuelve_204_y_envia_correo(
        self, client: TestClient, db_session: Session, make_user, _silence_email
    ) -> None:
        make_user(email="alumno@remaket.local", role=Role.STUDENT)
        response = client.post(
            "/auth/forgot-password", json={"email": "alumno@remaket.local"}
        )
        assert response.status_code == 204
        db_session.expire_all()
        user = db_session.query(User).filter_by(email="alumno@remaket.local").one()
        assert user.password_reset_token_hash is not None
        assert user.password_reset_token_expires_at is not None
        # El TestClient ejecuta las tareas en segundo plano antes de volver.
        [mail] = [m for m in _silence_email if m.get("to") == "alumno@remaket.local"]
        assert "reset-password?token=" in mail["body"]

    def test_si_el_envio_falla_responde_204_y_deja_el_fallo_en_el_log(
        self,
        client: TestClient,
        make_user,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        def _relay_caido(**_kwargs: object) -> None:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

        monkeypatch.setattr(notifications, "send_password_reset_email", _relay_caido)
        make_user(email="alumno@remaket.local", role=Role.STUDENT)

        with caplog.at_level(logging.ERROR, logger=notifications.logger.name):
            registrado = client.post(
                "/auth/forgot-password", json={"email": "alumno@remaket.local"}
            )
            desconocido = client.post(
                "/auth/forgot-password", json={"email": "nadie@remaket.local"}
            )

        # La misma respuesta para los dos: el fallo no delata el correo.
        assert (registrado.status_code, registrado.content) == (204, b"")
        assert (desconocido.status_code, desconocido.content) == (204, b"")
        assert "Fallo al enviar el correo de 'restablecimiento de contraseña'" in caplog.text
        assert "SMTPServerDisconnected" in caplog.text

    def test_email_desconocido_devuelve_204_sin_revelar_nada(
        self, client: TestClient
    ) -> None:
        response = client.post(
            "/auth/forgot-password", json={"email": "nadie@remaket.local"}
        )
        assert response.status_code == 204

    def test_email_invalido_devuelve_422(self, client: TestClient) -> None:
        response = client.post("/auth/forgot-password", json={"email": "invalido"})
        assert response.status_code == 422


class TestRequestPasswordReset:
    """El servicio prepara el correo, pero no lo envía: eso queda para después."""

    @pytest.fixture(autouse=True)
    def _sin_envios(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _no_debe_enviar(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("request_password_reset no debe enviar el correo")

        import app.services.email_service as email_service

        monkeypatch.setattr(email_service, "send_email", _no_debe_enviar)
        monkeypatch.setattr(notifications, "send_password_reset_email", _no_debe_enviar)

    def test_devuelve_el_correo_que_hay_que_enviar(
        self, db_session: Session, make_user
    ) -> None:
        make_user(email="alumno@remaket.local", role=Role.STUDENT)
        mail = request_password_reset(db_session, "alumno@remaket.local")
        assert mail is not None
        assert mail.to == "alumno@remaket.local"
        assert "/reset-password?token=" in mail.reset_url

    def test_devuelve_none_para_un_email_desconocido(self, db_session: Session) -> None:
        assert request_password_reset(db_session, "nadie@remaket.local") is None

    def test_devuelve_none_para_un_usuario_inactivo(
        self, db_session: Session, make_user
    ) -> None:
        make_user(email="baja@remaket.local", role=Role.STUDENT, is_active=False)
        assert request_password_reset(db_session, "baja@remaket.local") is None


async def _post_without_waiting_for_background(
    path: str, payload: dict
) -> tuple[int, asyncio.Task[None]]:
    """Llama a la app ASGI y vuelve en cuanto la respuesta está completa.

    A diferencia del ``TestClient`` (y de ``httpx.ASGITransport``), que esperan a
    que la app termine, incluidas sus tareas en segundo plano, aquí se devuelve
    el código en cuanto llega el último trozo del cuerpo, que es lo que vería el
    cliente, junto con la llamada a la app aún en curso.
    """
    body = json.dumps(payload).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"testserver"),
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    request_sent = False
    disconnected = asyncio.Event()
    response_complete = asyncio.Event()
    status: list[int] = []

    async def receive() -> dict:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            status.append(message["status"])
        elif message["type"] == "http.response.body" and not message.get("more_body"):
            response_complete.set()

    call = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(response_complete.wait(), timeout=5)
    return status[0], call


class TestForgotPasswordNoEsperaAlEnvio:
    """La respuesta sale antes de que empiece (o acabe) la conversación SMTP.

    El envío se sustituye por uno que se queda bloqueado hasta que el test lo
    suelta. Si la respuesta esperase al envío, nunca llegaría a completarse
    mientras está bloqueado y el test fallaría por plazo.
    """

    @pytest.fixture
    def _db(self, db_session: Session) -> Generator[None, None, None]:
        def _override_get_db() -> Generator[Session, None, None]:
            yield db_session

        app.dependency_overrides[get_db] = _override_get_db
        yield
        app.dependency_overrides.clear()

    def test_la_respuesta_llega_con_el_envio_aun_bloqueado(
        self, _db: None, make_user, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sending = threading.Event()
        release = threading.Event()
        delivered: list[str] = []

        def _relay_colgado(*, to: str, **_kwargs: object) -> None:
            sending.set()
            release.wait(timeout=5)
            delivered.append(to)

        monkeypatch.setattr(notifications, "send_password_reset_email", _relay_colgado)
        make_user(email="alumno@remaket.local", role=Role.STUDENT)

        async def scenario() -> None:
            status, call = await _post_without_waiting_for_background(
                "/auth/forgot-password", {"email": "alumno@remaket.local"}
            )
            try:
                assert status == 204
                assert delivered == []
                # El envío se ejecuta, pero después de responder.
                assert await asyncio.to_thread(sending.wait, 5)
                assert delivered == []
            finally:
                release.set()
                await asyncio.wait_for(call, timeout=5)
            assert delivered == ["alumno@remaket.local"]

        asyncio.run(scenario())


class TestResetPassword:
    def test_token_valido_cambia_la_password(
        self, client: TestClient, db_session: Session, make_user
    ) -> None:
        make_user(email="alumno@remaket.local", role=Role.STUDENT)
        client.post("/auth/forgot-password", json={"email": "alumno@remaket.local"})
        db_session.expire_all()
        user = db_session.query(User).filter_by(email="alumno@remaket.local").one()

        from app.services.user_service import _hash_token

        raw_token = "token-de-prueba"
        user.password_reset_token_hash = _hash_token(raw_token)
        db_session.commit()

        from datetime import datetime, timedelta

        user.password_reset_token_expires_at = datetime.now(UTC) + timedelta(
            hours=1
        )
        db_session.commit()

        response = client.post(
            "/auth/reset-password",
            json={"token": raw_token, "new_password": "NuevaPass1!"},
        )
        assert response.status_code == 204

        login = client.post(
            "/auth/login",
            json={"email": "alumno@remaket.local", "password": "NuevaPass1!"},
        )
        assert login.status_code == 200

    def test_token_invalido_devuelve_400(self, client: TestClient) -> None:
        response = client.post(
            "/auth/reset-password",
            json={"token": "token-malo", "new_password": "NuevaPass1!"},
        )
        assert response.status_code == 400

    def test_password_debil_devuelve_422(self, client: TestClient) -> None:
        response = client.post(
            "/auth/reset-password",
            json={"token": "x", "new_password": "debil"},
        )
        assert response.status_code == 422
