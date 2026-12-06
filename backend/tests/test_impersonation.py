"""Suplantación: un administrador actúa como otro usuario (issue #42)."""

import logging
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth.jwt import (
    IMPERSONATION_TTL_SECONDS,
    create_access_token,
    decode_access_token,
)
from app.config import settings
from app.models import User
from app.models.enums import Role

PASSWORD = "ChangeMe123!"
NEW_PASSWORD = "OtraClave-2026!"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def audit_log() -> Iterator[list[str]]:
    """Mensajes del registro de auditoría (no se propaga al logger raíz)."""
    records: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = _Capture()
    logger = logging.getLogger("remaket.audit")
    logger.addHandler(handler)
    yield records
    logger.removeHandler(handler)


@pytest.fixture()
def admin(make_user) -> User:
    return make_user(email="admin@remaket.local", role=Role.ADMIN)


@pytest.fixture()
def teacher(make_user, make_center) -> User:
    return make_user(
        email="profe@remaket.local", role=Role.TEACHER, training_center_id=make_center().id
    )


def impersonate(client: TestClient, actor: User, target: User, auth_headers) -> dict:
    response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(actor))
    assert response.status_code == 200, response.text
    return response.json()


class TestToken:
    def test_token_normal_sin_act(self) -> None:
        claims = decode_access_token(create_access_token("u1"))
        assert claims.subject == "u1"
        assert claims.actor is None

    def test_token_de_suplantacion_lleva_act(self) -> None:
        token = create_access_token("u1", actor="a1", expires_in_seconds=60)
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        assert payload["act"] == {"sub": "a1"}
        claims = decode_access_token(token)
        assert (claims.subject, claims.actor) == ("u1", "a1")

    @pytest.mark.parametrize("act", ["a1", {}, {"sub": ""}, {"sub": 3}])
    def test_act_mal_formado_se_rechaza(self, act: object) -> None:
        token = jwt.encode(
            {"sub": "u1", "act": act, "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            settings.jwt_secret,
            algorithm=settings.jwt_algorithm,
        )
        with pytest.raises(JWTError):
            decode_access_token(token)


class TestStart:
    def test_admin_suplanta_a_un_profesor(
        self, client: TestClient, admin: User, teacher: User, auth_headers, audit_log
    ) -> None:
        before = datetime.now(timezone.utc)
        body = impersonate(client, admin, teacher, auth_headers)

        assert body["user"]["email"] == teacher.email
        expires_at = datetime.fromisoformat(body["expires_at"])
        assert expires_at <= before + timedelta(seconds=IMPERSONATION_TTL_SECONDS + 5)
        claims = decode_access_token(body["access_token"])
        assert (claims.subject, claims.actor) == (teacher.id, admin.id)

        me = client.get("/users/me", headers=bearer(body["access_token"]))
        assert me.status_code == 200
        assert me.json()["email"] == teacher.email
        assert any(
            m.startswith("impersonation.start") and admin.email in m and teacher.email in m
            for m in audit_log
        )

    def test_el_token_actua_con_los_permisos_del_usuario(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        # Endpoint de administración: el token es del profesor, no del admin.
        assert client.get("/users/manage", headers=bearer(token)).status_code == 403
        assert client.get("/users/students", headers=bearer(token)).status_code == 200

    def test_admin_suplanta_a_un_alumno(
        self, client: TestClient, admin: User, make_user, auth_headers
    ) -> None:
        student = make_user(email="alumno@remaket.local", role=Role.STUDENT)
        assert impersonate(client, admin, student, auth_headers)["user"]["role"] == "STUDENT"

    def test_no_se_puede_suplantar_a_otro_admin(
        self, client: TestClient, admin: User, make_user, auth_headers
    ) -> None:
        other = make_user(email="otro-admin@remaket.local", role=Role.ADMIN)
        response = client.post(f"/auth/impersonate/{other.id}", headers=auth_headers(admin))
        assert response.status_code == 403

    def test_ni_a_uno_mismo(self, client: TestClient, admin: User, auth_headers) -> None:
        response = client.post(f"/auth/impersonate/{admin.id}", headers=auth_headers(admin))
        assert response.status_code == 403

    @pytest.mark.parametrize("role", [Role.TEACHER, Role.STUDENT])
    def test_solo_administradores(
        self, client: TestClient, make_user, role: Role, auth_headers
    ) -> None:
        actor = make_user(email="actor@remaket.local", role=role)
        target = make_user(email="target@remaket.local", role=Role.STUDENT)
        response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(actor))
        assert response.status_code == 403

    def test_usuario_inexistente_devuelve_404(
        self, client: TestClient, admin: User, auth_headers
    ) -> None:
        response = client.post("/auth/impersonate/no-existe", headers=auth_headers(admin))
        assert response.status_code == 404

    def test_usuario_desactivado_devuelve_409(
        self, client: TestClient, admin: User, make_user, auth_headers
    ) -> None:
        target = make_user(email="baja@remaket.local", role=Role.STUDENT, is_active=False)
        response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(admin))
        assert response.status_code == 409

    def test_sin_token_devuelve_401(self, client: TestClient, teacher: User) -> None:
        assert client.post(f"/auth/impersonate/{teacher.id}").status_code == 401


class TestSession:
    def test_cada_peticion_queda_en_auditoria_con_el_actor(
        self, client: TestClient, admin: User, teacher: User, auth_headers, audit_log
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        client.get("/users/me", headers=bearer(token))
        assert any(
            m.startswith("impersonation.request")
            and f"actor={admin.email}" in m
            and f"user={teacher.email}" in m
            and "path=/users/me" in m
            for m in audit_log
        )

    def test_no_se_pueden_inyectar_lineas_en_la_auditoria(
        self, client: TestClient, admin: User, teacher: User, auth_headers, audit_log
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        # Ruta con parámetro: la auditoría se escribe antes de comprobar el rol.
        client.post("/auth/impersonate/x%20actor=y", headers=bearer(token))
        [line] = [m for m in audit_log if "actor=y" in m]
        assert 'path="/auth/impersonate/x actor=y"' in line

    def test_los_saltos_de_linea_se_escapan(self) -> None:
        from app.audit import _value

        assert _value("a\nb") == '"a\\nb"'
        assert _value("normal@remaket.local") == "normal@remaket.local"

    def test_el_token_caduca(
        self, client: TestClient, admin: User, teacher: User
    ) -> None:
        token = create_access_token(teacher.id, actor=admin.id, expires_in_seconds=-1)
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_admin_se_desactiva(
        self,
        client: TestClient,
        db_session: Session,
        admin: User,
        teacher: User,
        auth_headers,
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        admin.is_active = False
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_admin_pierde_el_rol(
        self,
        client: TestClient,
        db_session: Session,
        admin: User,
        teacher: User,
        auth_headers,
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        admin.role = Role.TEACHER
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_suplantado_pasa_a_admin(
        self,
        client: TestClient,
        db_session: Session,
        admin: User,
        teacher: User,
        auth_headers,
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        teacher.role = Role.ADMIN
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_no_se_puede_encadenar(
        self, client: TestClient, admin: User, teacher: User, make_user, auth_headers
    ) -> None:
        student = make_user(email="alumno@remaket.local", role=Role.STUDENT)
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        response = client.post(f"/auth/impersonate/{student.id}", headers=bearer(token))
        assert response.status_code == 403


class TestBlockedActions:
    def test_no_puede_cambiar_la_contrasena(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        response = client.post(
            "/users/me/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            headers=bearer(token),
        )
        assert response.status_code == 403

    def test_no_puede_usar_el_cambio_forzado(
        self, client: TestClient, admin: User, make_user, auth_headers
    ) -> None:
        student = make_user(
            email="nuevo@remaket.local", role=Role.STUDENT, must_change_password=True
        )
        token = impersonate(client, admin, student, auth_headers)["access_token"]
        response = client.post(
            "/users/me/force-change-password",
            json={"new_password": NEW_PASSWORD},
            headers=bearer(token),
        )
        assert response.status_code == 403

    def test_no_puede_sincronizar_con_isardvdi(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        response = client.post(
            "/users/me/linked-accounts/isard/sync",
            json={"password": PASSWORD},
            headers=bearer(token),
        )
        assert response.status_code == 403

    def test_el_propio_usuario_si_puede(
        self, client: TestClient, teacher: User, auth_headers
    ) -> None:
        response = client.post(
            "/users/me/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            headers=auth_headers(teacher),
        )
        assert response.status_code == 204


class TestStop:
    def test_registra_el_fin(
        self, client: TestClient, admin: User, teacher: User, auth_headers, audit_log
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)["access_token"]
        assert client.delete("/auth/impersonate", headers=bearer(token)).status_code == 204
        assert any(
            m.startswith("impersonation.stop") and admin.email in m and teacher.email in m
            for m in audit_log
        )

    def test_sin_suplantar_devuelve_409(
        self, client: TestClient, teacher: User, auth_headers
    ) -> None:
        response = client.delete("/auth/impersonate", headers=auth_headers(teacher))
        assert response.status_code == 409
