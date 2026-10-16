"""Tests de integración de los endpoints de autenticación.

Cubren el refactor de Fase 1: `forgot_password` delegado en el service y los
validadores compartidos de email/contraseña.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from app.models.enums import Role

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
        self, client: TestClient, db_session: Session, make_user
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

        from datetime import datetime, timedelta, timezone

        user.password_reset_token_expires_at = datetime.now(timezone.utc) + timedelta(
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
