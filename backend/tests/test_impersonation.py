"""Suplantación: la administración (#42) o el profesorado (#48) actúan como otro usuario."""

import logging
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.jwt import (
    IMPERSONATION_TTL_SECONDS,
    InvalidTokenError,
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
        with pytest.raises(InvalidTokenError):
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

    def test_el_alumnado_no_puede_suplantar(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        actor = make_user(email="actor@remaket.local", role=Role.STUDENT)
        target = make_user(email="target@remaket.local", role=Role.STUDENT)
        response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(actor))
        assert response.status_code == 403

    def test_la_administracion_tiene_acceso_completo(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        body = impersonate(client, admin, teacher, auth_headers)
        assert body["read_only"] is False
        assert decode_access_token(body["access_token"]).read_only is False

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

    def test_scope_desconocido_se_rechaza(
        self, client: TestClient, admin: User, teacher: User
    ) -> None:
        token = jwt.encode(
            {
                "sub": teacher.id,
                "act": {"sub": admin.id},
                "scope": "write",
                "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            settings.jwt_secret,
            algorithm=settings.jwt_algorithm,
        )
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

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


# ─── Profesorado: sus alumnos, en solo lectura (#48) ──────────────────────────


@pytest.fixture()
def student(make_user, teacher: User) -> User:
    return make_user(
        email="alumno@remaket.local", role=Role.STUDENT, training_center_id=teacher.training_center_id
    )


class TestTeacherStart:
    def test_profesor_suplanta_a_un_alumno_de_su_centro(
        self, client: TestClient, teacher: User, student: User, auth_headers, audit_log
    ) -> None:
        body = impersonate(client, teacher, student, auth_headers)

        assert body["user"]["email"] == student.email
        assert body["read_only"] is True
        claims = decode_access_token(body["access_token"])
        assert (claims.subject, claims.actor, claims.read_only) == (student.id, teacher.id, True)
        me = client.get("/users/me", headers=bearer(body["access_token"]))
        assert me.status_code == 200 and me.json()["email"] == student.email
        [start] = [m for m in audit_log if m.startswith("impersonation.start")]
        assert f"actor={teacher.email}" in start and "actor_role=TEACHER" in start
        assert "scope=read" in start

    def test_ni_alumnos_de_otro_centro(
        self, client: TestClient, teacher: User, make_user, make_center, auth_headers
    ) -> None:
        other_center = make_center(name="Otro", code="OTRO")
        other = make_user(email="ajeno@remaket.local", training_center_id=other_center.id)
        response = client.post(f"/auth/impersonate/{other.id}", headers=auth_headers(teacher))
        assert response.status_code == 403

    def test_ni_alumnos_sin_centro(
        self, client: TestClient, teacher: User, make_user, auth_headers
    ) -> None:
        other = make_user(email="sin-centro@remaket.local")
        response = client.post(f"/auth/impersonate/{other.id}", headers=auth_headers(teacher))
        assert response.status_code == 403

    def test_un_profesor_sin_centro_no_suplanta_a_nadie(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        loose = make_user(email="profe-suelto@remaket.local", role=Role.TEACHER)
        target = make_user(email="alumno-suelto@remaket.local")
        response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(loose))
        assert response.status_code == 403

    @pytest.mark.parametrize("role", [Role.TEACHER, Role.ADMIN])
    def test_ni_profesores_ni_administradores_de_su_centro(
        self, client: TestClient, teacher: User, make_user, role: Role, auth_headers
    ) -> None:
        other = make_user(
            email="colega@remaket.local", role=role, training_center_id=teacher.training_center_id
        )
        response = client.post(f"/auth/impersonate/{other.id}", headers=auth_headers(teacher))
        assert response.status_code == 403

    def test_ni_a_si_mismo(self, client: TestClient, teacher: User, auth_headers) -> None:
        response = client.post(f"/auth/impersonate/{teacher.id}", headers=auth_headers(teacher))
        assert response.status_code == 403

    def test_alumno_desactivado_devuelve_409(
        self, client: TestClient, teacher: User, make_user, auth_headers
    ) -> None:
        target = make_user(
            email="baja@remaket.local", is_active=False, training_center_id=teacher.training_center_id
        )
        response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(teacher))
        assert response.status_code == 409


class TestTeacherSession:
    def test_deja_de_valer_si_el_alumno_cambia_de_centro(
        self,
        client: TestClient,
        db_session: Session,
        teacher: User,
        student: User,
        make_center,
        auth_headers,
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        student.training_center_id = make_center(name="Otro", code="OTRO").id
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_profesor_cambia_de_centro(
        self,
        client: TestClient,
        db_session: Session,
        teacher: User,
        student: User,
        make_center,
        auth_headers,
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        teacher.training_center_id = make_center(name="Otro", code="OTRO").id
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_profesor_pierde_el_rol(
        self, client: TestClient, db_session: Session, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        teacher.role = Role.STUDENT
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_profesor_se_desactiva(
        self, client: TestClient, db_session: Session, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        teacher.is_active = False
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_deja_de_valer_si_el_alumno_se_desactiva(
        self, client: TestClient, db_session: Session, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        student.is_active = False
        db_session.commit()
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_un_token_de_profesor_sin_solo_lectura_no_vale(
        self, client: TestClient, teacher: User, student: User
    ) -> None:
        # Un token así no lo emite la API: si apareciera, no da acceso completo.
        token = create_access_token(student.id, actor=teacher.id, expires_in_seconds=60)
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_no_se_puede_encadenar(
        self, client: TestClient, teacher: User, student: User, make_user, auth_headers
    ) -> None:
        other = make_user(email="otro@remaket.local", training_center_id=teacher.training_center_id)
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        response = client.post(f"/auth/impersonate/{other.id}", headers=bearer(token))
        assert response.status_code == 403


class TestReadOnly:
    def test_puede_consultar(
        self, client: TestClient, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        for path in ("/users/me", "/reservations/me", "/users/me/linked-accounts"):
            assert client.get(path, headers=bearer(token)).status_code == 200, path

    def test_no_puede_reservar(
        self, client: TestClient, teacher: User, student: User, make_slot, auth_headers, audit_log
    ) -> None:
        _, slot = make_slot(training_center_id=teacher.training_center_id, created_by_id=teacher.id)
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        response = client.post("/reservations", json={"slot_id": slot.id}, headers=bearer(token))
        assert response.status_code == 403
        assert client.get("/reservations/me", headers=auth_headers(student)).json() == []
        # El intento también queda en la auditoría.
        assert any(
            m.startswith("impersonation.request") and "method=POST" in m and "path=/reservations" in m
            for m in audit_log
        )

    def test_no_puede_cancelar(
        self,
        client: TestClient,
        db_session: Session,
        teacher: User,
        student: User,
        make_slot,
        auth_headers,
    ) -> None:
        _, slot = make_slot(training_center_id=teacher.training_center_id, created_by_id=teacher.id)
        created = client.post(
            "/reservations", json={"slot_id": slot.id}, headers=auth_headers(student)
        ).json()
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        response = client.delete(f"/reservations/{created['id']}", headers=bearer(token))
        assert response.status_code == 403
        [row] = client.get("/reservations/me", headers=auth_headers(student)).json()
        assert row["status"] == "CONFIRMED"

    def test_no_puede_cambiar_el_perfil(
        self, client: TestClient, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        response = client.patch("/users/me", json={"locale": "EN"}, headers=bearer(token))
        assert response.status_code == 403
        assert client.get("/users/me", headers=auth_headers(student)).json()["locale"] == "ES"

    def test_puede_volver_a_su_sesion(
        self, client: TestClient, teacher: User, student: User, auth_headers, audit_log
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)["access_token"]
        assert client.delete("/auth/impersonate", headers=bearer(token)).status_code == 204
        assert any(
            m.startswith("impersonation.stop") and teacher.email in m and student.email in m
            for m in audit_log
        )
