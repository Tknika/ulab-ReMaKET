"""Historial de suplantaciones (#87): tablas, validación del token, consulta y retención."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events
from app.auth.jwt import create_access_token, decode_access_token, encode_access_token
from app.config import settings
from app.models import ImpersonationRequest, ImpersonationSession, User
from app.models.enums import Role
from app.services import impersonation_history
from app.workers import retention


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin(make_user) -> User:
    return make_user(email="admin@remaket.local", role=Role.ADMIN)


@pytest.fixture()
def teacher(make_user, make_center) -> User:
    return make_user(email="profe@remaket.local", role=Role.TEACHER, training_center_id=make_center().id)


@pytest.fixture()
def student(make_user, teacher: User) -> User:
    return make_user(
        email="alumno@remaket.local", role=Role.STUDENT, training_center_id=teacher.training_center_id
    )


@pytest.fixture()
def published(monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict, set[str]]]:
    sent: list[tuple[dict, set[str]]] = []
    monkeypatch.setattr(events, "_publish", lambda _s, message, audience: sent.append((message, audience)))
    return sent


def impersonate(client: TestClient, actor: User, target: User, auth_headers) -> str:
    response = client.post(f"/auth/impersonate/{target.id}", headers=auth_headers(actor))
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def requests_of(db: Session, session_id: str) -> list[tuple[str, str]]:
    rows = db.scalars(
        select(ImpersonationRequest)
        .where(ImpersonationRequest.session_id == session_id)
        .order_by(ImpersonationRequest.id)
    ).all()
    return [(r.method, r.path) for r in rows]


def add_session(db: Session, actor: User, target: User, started_at: datetime) -> ImpersonationSession:
    session = ImpersonationSession(
        actor_id=actor.id,
        actor_email=actor.email,
        actor_role=actor.role,
        user_id=target.id,
        user_email=target.email,
        user_role=target.role,
        read_only=actor.role != Role.ADMIN,
        started_at=started_at,
        expires_at=started_at + timedelta(hours=1),
    )
    db.add(session)
    db.flush()
    return session


class TestRegistro:
    def test_el_inicio_crea_la_sesion_con_su_id_en_el_token(
        self, client: TestClient, db_session: Session, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        claims = decode_access_token(token)
        session = db_session.get(ImpersonationSession, claims.session_id)
        assert session is not None
        assert (session.actor_id, session.actor_email, session.actor_role) == (admin.id, admin.email, Role.ADMIN)
        assert (session.user_id, session.user_email, session.user_role) == (teacher.id, teacher.email, Role.TEACHER)
        assert session.read_only is False
        # ``exp`` va en segundos enteros.
        assert abs(session.expires_at - claims.expires_at) < timedelta(seconds=1)
        assert session.ended_at is None

    def test_el_profesorado_queda_como_solo_lectura(
        self, client: TestClient, db_session: Session, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)
        session = db_session.get(ImpersonationSession, decode_access_token(token).session_id)
        assert session is not None and session.read_only is True

    def test_cada_peticion_queda_registrada(
        self, client: TestClient, db_session: Session, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        client.get("/users/me", headers=bearer(token))
        client.get("/reservations/me", headers=bearer(token))
        session_id = decode_access_token(token).session_id
        assert requests_of(db_session, session_id) == [("GET", "/users/me"), ("GET", "/reservations/me")]

    def test_tambien_las_rechazadas_por_solo_lectura(
        self, client: TestClient, db_session: Session, teacher: User, student: User, auth_headers
    ) -> None:
        token = impersonate(client, teacher, student, auth_headers)
        response = client.patch("/users/me", json={"locale": "EN"}, headers=bearer(token))
        assert response.status_code == 403
        assert requests_of(db_session, decode_access_token(token).session_id) == [("PATCH", "/users/me")]

    def test_volver_a_mi_sesion_anota_el_fin(
        self, client: TestClient, db_session: Session, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        assert client.delete("/auth/impersonate", headers=bearer(token)).status_code == 204
        session = db_session.get(ImpersonationSession, decode_access_token(token).session_id)
        assert session is not None
        db_session.refresh(session)
        assert session.ended_at is not None

    def test_volver_a_mi_sesion_revoca_el_token(
        self, client: TestClient, db_session: Session, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        assert client.get("/users/me", headers=bearer(token)).status_code == 200
        assert client.delete("/auth/impersonate", headers=bearer(token)).status_code == 204
        assert client.get("/users/me", headers=bearer(token)).status_code == 401
        # Volver otra vez tampoco vale (la web lo ignora), y el fin no cambia.
        session = db_session.get(ImpersonationSession, decode_access_token(token).session_id)
        assert session is not None
        db_session.refresh(session)
        ended_at = session.ended_at
        assert client.delete("/auth/impersonate", headers=bearer(token)).status_code == 401
        db_session.refresh(session)
        assert session.ended_at == ended_at
        # Las peticiones rechazadas no se registran: la suplantación ya terminó.
        assert requests_of(db_session, session.id) == [("GET", "/users/me"), ("DELETE", "/auth/impersonate")]
        # La sesión propia sigue intacta.
        assert client.get("/users/me", headers=auth_headers(admin)).status_code == 200

    def test_una_suplantacion_nueva_no_depende_de_la_anterior(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        old = impersonate(client, admin, teacher, auth_headers)
        client.delete("/auth/impersonate", headers=bearer(old))
        new = impersonate(client, admin, teacher, auth_headers)
        assert client.get("/users/me", headers=bearer(new)).status_code == 200

    def test_borrar_la_cuenta_conserva_el_historial(
        self, client: TestClient, db_session: Session, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        session_id = decode_access_token(token).session_id
        assert client.delete(f"/users/manage/{teacher.id}", headers=auth_headers(admin)).status_code == 204
        db_session.expire_all()
        session = db_session.get(ImpersonationSession, session_id)
        assert session is not None
        assert (session.user_id, session.user_email) == (None, teacher.email)


class TestToken:
    def test_sin_jti_no_vale(self, client: TestClient, admin: User, teacher: User) -> None:
        """Un token de suplantación fuera del historial no vale (p. ej. uno anterior a él)."""
        token = create_access_token(teacher.id, actor=admin.id, expires_in_seconds=60)
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    @pytest.mark.parametrize("jti", ["otra", ""])
    def test_con_jti_desconocido_o_vacio_no_vale(
        self, client: TestClient, admin: User, teacher: User, jti: str
    ) -> None:
        token, _ = encode_access_token(teacher.id, actor=admin.id, expires_in_seconds=60, session_id=jti)
        assert client.get("/users/me", headers=bearer(token)).status_code == 401

    def test_el_jti_tiene_que_ser_de_esa_pareja(
        self, client: TestClient, admin: User, teacher: User, make_user, auth_headers
    ) -> None:
        """El id de una suplantación no sirve para fabricar otra (con otro usuario)."""
        session_id = decode_access_token(impersonate(client, admin, teacher, auth_headers)).session_id
        other = make_user(email="otro@remaket.local", role=Role.TEACHER)
        token, _ = encode_access_token(other.id, actor=admin.id, expires_in_seconds=60, session_id=session_id)
        assert client.get("/users/me", headers=bearer(token)).status_code == 401


class TestConsulta:
    def test_solo_la_administracion(
        self, client: TestClient, teacher: User, student: User, auth_headers
    ) -> None:
        assert client.get("/admin/impersonations", headers=auth_headers(teacher)).status_code == 403
        assert client.get("/admin/impersonations", headers=auth_headers(student)).status_code == 403
        assert client.get("/admin/impersonations").status_code == 401

    def test_lista_con_peticiones_y_paginacion(
        self, client: TestClient, admin: User, teacher: User, student: User, auth_headers
    ) -> None:
        first = impersonate(client, admin, teacher, auth_headers)
        client.get("/users/me", headers=bearer(first))
        second = impersonate(client, teacher, student, auth_headers)

        body = client.get("/admin/impersonations", headers=auth_headers(admin)).json()
        assert body["total"] == 2
        assert body["retention_days"] == settings.impersonation_retention_days
        newest, oldest = body["items"]
        assert newest["id"] == decode_access_token(second).session_id
        assert (newest["actor_email"], newest["user_email"], newest["read_only"]) == (
            teacher.email,
            student.email,
            True,
        )
        assert newest["request_count"] == 0 and newest["last_request_at"] is None
        assert oldest["request_count"] == 1 and oldest["last_request_at"] is not None

        page = client.get("/admin/impersonations?limit=1&offset=1", headers=auth_headers(admin)).json()
        assert page["total"] == 2
        assert [i["id"] for i in page["items"]] == [oldest["id"]]

    def test_filtros(
        self, db_session: Session, admin: User, teacher: User, student: User
    ) -> None:
        now = datetime(2026, 6, 15, 10, tzinfo=timezone.utc)
        a = add_session(db_session, admin, teacher, now - timedelta(days=10))
        b = add_session(db_session, teacher, student, now)

        def ids(**filters) -> list[str]:
            return [i.id for i in impersonation_history.list_sessions(db_session, **filters).items]

        assert ids(q="ALUMNO@") == [b.id]
        assert ids(q="profe") == [b.id, a.id]  # quien suplanta o el suplantado
        assert ids(user_id=admin.id) == [a.id]
        assert ids(date_from=now.date()) == [b.id]
        assert ids(date_to=(now - timedelta(days=1)).date()) == [a.id]
        assert ids(date_from=now.date(), date_to=now.date()) == [b.id]

    def test_los_dias_son_de_madrid(self, db_session: Session, admin: User, teacher: User) -> None:
        # 23:30 UTC del 14 de junio = 01:30 del 15 en Madrid.
        late = add_session(db_session, admin, teacher, datetime(2026, 6, 14, 23, 30, tzinfo=timezone.utc))
        page = impersonation_history.list_sessions(db_session, date_from=datetime(2026, 6, 15).date())
        assert [i.id for i in page.items] == [late.id]

    def test_peticiones_de_una_suplantacion(
        self, client: TestClient, admin: User, teacher: User, auth_headers
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        client.get("/users/me", headers=bearer(token))
        session_id = decode_access_token(token).session_id
        response = client.get(f"/admin/impersonations/{session_id}/requests", headers=auth_headers(admin))
        assert response.status_code == 200
        assert [(r["method"], r["path"]) for r in response.json()] == [("GET", "/users/me")]

    def test_peticiones_de_una_inexistente_404(self, client: TestClient, admin: User, auth_headers) -> None:
        response = client.get("/admin/impersonations/nada/requests", headers=auth_headers(admin))
        assert response.status_code == 404

    def test_parametros_fuera_de_rango(self, client: TestClient, admin: User, auth_headers) -> None:
        for query in ("limit=0", "limit=201", "offset=-1", "date_from=ayer"):
            assert client.get(f"/admin/impersonations?{query}", headers=auth_headers(admin)).status_code == 422


class TestEventos:
    def test_inicio_peticiones_y_fin_avisan_a_la_administracion(
        self, client: TestClient, admin: User, teacher: User, auth_headers, published
    ) -> None:
        token = impersonate(client, admin, teacher, auth_headers)
        client.get("/users/me", headers=bearer(token))
        client.delete("/auth/impersonate", headers=bearer(token))
        sent = [(m, a) for m, a in published if m["type"] == "impersonations.changed"]
        # Inicio, la petición GET, la petición DELETE y el fin.
        assert len(sent) == 4
        assert all(m == {"type": "impersonations.changed"} and a == {events.ADMINS} for m, a in sent)


class TestRetencion:
    def test_borra_lo_anterior_a_la_retencion_con_sus_peticiones(
        self, db_session: Session, admin: User, teacher: User, published
    ) -> None:
        now = datetime(2026, 6, 15, tzinfo=timezone.utc)
        days = settings.impersonation_retention_days
        old = add_session(db_session, admin, teacher, now - timedelta(days=days, minutes=1))
        db_session.add(ImpersonationRequest(session_id=old.id, at=old.started_at, method="GET", path="/x"))
        kept = add_session(db_session, admin, teacher, now - timedelta(days=days - 1))
        db_session.commit()
        old_id, kept_id = old.id, kept.id

        assert impersonation_history.purge(db_session, now=now) == 1
        db_session.expire_all()
        assert db_session.get(ImpersonationSession, old_id) is None
        assert db_session.get(ImpersonationSession, kept_id) is not None
        assert db_session.scalar(select(func.count()).select_from(ImpersonationRequest)) == 0
        assert ({"type": "impersonations.changed"}, {events.ADMINS}) in published

    def test_sin_nada_que_borrar_no_avisa(self, db_session: Session, published) -> None:
        assert impersonation_history.purge(db_session) == 0
        assert published == []

    def test_el_worker_no_se_detiene_si_falla(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(_db: Session) -> int:
            raise RuntimeError("sin base de datos")

        monkeypatch.setattr(impersonation_history, "purge", boom)
        retention.tick()  # no lanza
