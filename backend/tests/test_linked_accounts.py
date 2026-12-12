"""Cuentas vinculadas (API): cuándo se encola la contraseña y qué ve el usuario.

La API solo cifra la contraseña con la clave pública del worker y la deja en
``password_outbox``; nunca la guarda en claro ni habla con IsardVDI.
"""

import threading
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.integrations.isard import IsardSettings
from app.models import LinkedAccount, PasswordOutbox, User
from app.models.enums import LinkedAccountStatus, Role
from app.sealing import generate_keypair, unseal
from app.services import linked_accounts, user_service

PASSWORD = "ChangeMe123!"
NEW = "Otra-Clave-2026!"
LOGIN_URL = "https://isard.example.org/login/form/remaket"


@pytest.fixture(scope="module")
def keys() -> tuple[str, str]:
    return generate_keypair(2048)


@pytest.fixture(autouse=True)
def isard_on(monkeypatch: pytest.MonkeyPatch, keys):
    settings = IsardSettings(password_public_key=keys[0], login_url=LOGIN_URL)
    monkeypatch.setattr(linked_accounts, "get_isard_settings", lambda: settings)
    return settings


@pytest.fixture()
def center(make_center):
    return make_center(code="LNK")


@pytest.fixture()
def admin(make_user):
    return make_user(email="admin@remaket.local", role=Role.ADMIN)


@pytest.fixture()
def teacher(make_user, center):
    return make_user(email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id)


def queued(db_session, user, keys) -> str | None:
    """Contraseña en cola para el usuario, ya descifrada (como haría el worker)."""
    db_session.expire_all()
    row = db_session.query(PasswordOutbox).filter_by(user_id=user.id).first()
    return unseal(keys[1], row.sealed) if row else None


def account(db_session, user) -> LinkedAccount | None:
    db_session.expire_all()
    return db_session.query(LinkedAccount).filter_by(user_id=user.id).first()


class TestQueue:
    def test_al_crear_un_profesor_se_encola_su_contrasena_cifrada(
        self, client: TestClient, admin, center, auth_headers, db_session, keys
    ) -> None:
        response = client.post(
            "/users/teachers",
            headers=auth_headers(admin),
            json={"first_name": "Ana", "last_name": "G", "email": "ana@centro.eus",
                  "password": NEW, "locale": "ES", "training_center_id": center.id},
        )
        assert response.status_code == 201
        from app.models import User

        ana = db_session.query(User).filter_by(email="ana@centro.eus").one()
        row = db_session.query(PasswordOutbox).filter_by(user_id=ana.id).one()
        assert NEW not in row.sealed  # nunca en claro
        assert queued(db_session, ana, keys) == NEW
        assert account(db_session, ana).status == LinkedAccountStatus.NEEDS_PASSWORD

    def test_al_crear_un_administrador_tambien(
        self, client: TestClient, admin, auth_headers, db_session, keys
    ) -> None:
        client.post(
            "/users/admins",
            headers=auth_headers(admin),
            json={"first_name": "Jon", "last_name": "A", "email": "jon@remaket.eus",
                  "password": NEW, "locale": "EU"},
        )
        from app.models import User

        jon = db_session.query(User).filter_by(email="jon@remaket.eus").one()
        assert queued(db_session, jon, keys) == NEW

    @pytest.mark.parametrize("role,with_center", [(Role.STUDENT, True), (Role.TEACHER, False)])
    def test_el_alumnado_y_el_profesorado_sin_centro_no_tienen_cuenta(
        self, db_session, make_user, center, keys, role, with_center
    ) -> None:
        user = make_user(email="x@remaket.local", role=role,
                         training_center_id=center.id if with_center else None)
        assert linked_accounts.queue_password(db_session, user, NEW) is False
        assert queued(db_session, user, keys) is None

    def test_cambiar_la_contrasena_sustituye_la_de_la_cola(
        self, client: TestClient, teacher, auth_headers, db_session, keys
    ) -> None:
        linked_accounts.queue_password(db_session, teacher, "Anterior-2026!")
        response = client.post(
            "/users/me/password", headers=auth_headers(teacher),
            json={"current_password": PASSWORD, "new_password": NEW},
        )
        assert response.status_code == 204
        assert queued(db_session, teacher, keys) == NEW
        assert db_session.query(PasswordOutbox).count() == 1

    def test_la_contrasena_nueva_no_hereda_los_fallos_de_la_anterior(
        self, teacher, db_session, keys
    ) -> None:
        linked_accounts.queue_password(db_session, teacher, "Anterior-2026!")
        row = db_session.query(PasswordOutbox).filter_by(user_id=teacher.id).one()
        row.attempts, row.last_error = 3, "IsardVDI 429 too_many_requests"
        row.next_attempt_at = datetime.now(timezone.utc) + timedelta(hours=1)
        db_session.commit()

        linked_accounts.queue_password(db_session, teacher, NEW)
        db_session.expire_all()
        row = db_session.query(PasswordOutbox).filter_by(user_id=teacher.id).one()
        assert unseal(keys[1], row.sealed) == NEW
        # Sin intentos, error ni espera: el worker la aplica en el siguiente ciclo.
        assert (row.attempts, row.last_error, row.next_attempt_at) == (0, None, None)

    def test_cambio_forzado(self, client: TestClient, teacher, auth_headers, db_session, keys) -> None:
        teacher.must_change_password = True
        db_session.commit()
        client.post("/users/me/force-change-password", headers=auth_headers(teacher),
                    json={"new_password": NEW})
        assert queued(db_session, teacher, keys) == NEW

    def test_el_administrador_cambia_la_contrasena(
        self, client: TestClient, admin, teacher, auth_headers, db_session, keys
    ) -> None:
        response = client.patch(
            f"/users/manage/{teacher.id}/password", headers=auth_headers(admin),
            json={"new_password": NEW, "force_change_password": False},
        )
        assert response.status_code == 204
        assert queued(db_session, teacher, keys) == NEW

    def test_restablecer_con_el_enlace_del_correo(
        self, client: TestClient, teacher, db_session, keys
    ) -> None:
        token = user_service.create_password_reset_token(db_session, teacher.email)
        response = client.post("/auth/reset-password", json={"token": token, "new_password": NEW})
        assert response.status_code == 204
        assert queued(db_session, teacher, keys) == NEW

    def test_el_login_vincula_a_quien_no_esta_vinculado(
        self, client: TestClient, teacher, db_session, keys
    ) -> None:
        assert client.post("/auth/login", json={"email": teacher.email, "password": PASSWORD}).status_code == 200
        assert queued(db_session, teacher, keys) == PASSWORD

    def test_el_login_no_reenvia_la_contrasena_de_quien_ya_esta_vinculado(
        self, client: TestClient, teacher, db_session, keys
    ) -> None:
        db_session.add(LinkedAccount(user_id=teacher.id, provider="isard", status=LinkedAccountStatus.LINKED))
        db_session.commit()
        client.post("/auth/login", json={"email": teacher.email, "password": PASSWORD})
        assert queued(db_session, teacher, keys) is None

    def test_sin_clave_publica_no_se_encola_nada(
        self, monkeypatch, teacher, db_session, keys
    ) -> None:
        monkeypatch.setattr(linked_accounts, "get_isard_settings", lambda: IsardSettings())
        assert linked_accounts.queue_password(db_session, teacher, NEW) is False
        assert queued(db_session, teacher, keys) is None


class TestProfile:
    def test_el_profesor_ve_su_cuenta_de_isardvdi(
        self, client: TestClient, teacher, auth_headers, db_session
    ) -> None:
        linked_accounts.queue_password(db_session, teacher, NEW)
        [row] = client.get("/users/me/linked-accounts", headers=auth_headers(teacher)).json()
        assert row["provider"] == "isard"
        assert row["status"] == "NEEDS_PASSWORD"
        assert row["username"] == teacher.email
        assert row["login_url"] == LOGIN_URL
        assert row["syncing"] is True

    def test_el_alumnado_no_tiene_cuentas_vinculadas(
        self, client: TestClient, make_user, center, auth_headers
    ) -> None:
        student = make_user(email="alumno@remaket.local", training_center_id=center.id)
        assert client.get("/users/me/linked-accounts", headers=auth_headers(student)).json() == []

    def test_sincronizar_exige_la_contrasena_de_remaket(
        self, client: TestClient, teacher, auth_headers, db_session, keys
    ) -> None:
        url = "/users/me/linked-accounts/isard/sync"
        wrong = client.post(url, headers=auth_headers(teacher), json={"password": "otra-cosa"})
        assert wrong.status_code == 400
        assert queued(db_session, teacher, keys) is None

        ok = client.post(url, headers=auth_headers(teacher), json={"password": PASSWORD})
        assert ok.status_code == 202
        assert queued(db_session, teacher, keys) == PASSWORD

    def test_sincronizar_un_proveedor_desconocido_o_sin_cuenta(
        self, client: TestClient, teacher, make_user, center, auth_headers
    ) -> None:
        unknown = client.post("/users/me/linked-accounts/uds/sync", headers=auth_headers(teacher),
                              json={"password": PASSWORD})
        assert unknown.status_code == 404
        student = make_user(email="alumno@remaket.local", training_center_id=center.id)
        no_account = client.post("/users/me/linked-accounts/isard/sync", headers=auth_headers(student),
                                 json={"password": PASSWORD})
        assert no_account.status_code == 409

    def test_requiere_autenticacion(self, client: TestClient) -> None:
        assert client.get("/users/me/linked-accounts").status_code == 401


class TestAdminList:
    """Columna «Cuentas vinculadas» de la lista de usuarios de la administración."""

    def _accounts(self, client: TestClient, admin, auth_headers) -> dict[str, list[dict]]:
        response = client.get("/users/manage", headers=auth_headers(admin))
        assert response.status_code == 200, response.text
        return {u["email"]: u["linked_accounts"] for u in response.json()}

    def test_estado_de_cada_cuenta(
        self, client: TestClient, admin, teacher, center, make_user, auth_headers, db_session
    ) -> None:
        student = make_user(email="alumna@remaket.local", training_center_id=center.id)
        retired = make_user(
            email="ex@remaket.local", role=Role.TEACHER, training_center_id=center.id, is_active=False
        )
        db_session.add_all([
            LinkedAccount(user_id=admin.id, provider="isard", status=LinkedAccountStatus.LINKED),
            LinkedAccount(
                user_id=teacher.id, provider="isard", status=LinkedAccountStatus.ERROR, last_error="rechazada"
            ),
            LinkedAccount(user_id=retired.id, provider="isard", status=LinkedAccountStatus.DISABLED),
        ])
        db_session.commit()
        accounts = self._accounts(client, admin, auth_headers)

        def summary(status: str, *, syncing: bool = False, last_error: str | None = None) -> list[dict]:
            return [{"provider": "isard", "status": status, "syncing": syncing, "last_error": last_error}]

        assert accounts[admin.email] == summary("LINKED")
        assert accounts[teacher.email] == summary("ERROR", last_error="rechazada")
        assert accounts[retired.email] == summary("DISABLED")
        assert accounts[student.email] == []

    def test_sin_fila_aun_y_contrasena_en_cola(
        self, client: TestClient, admin, center, auth_headers, db_session
    ) -> None:
        # Un profesor recién creado: la API encola su contraseña (y crea la fila).
        created = client.post(
            "/users/teachers",
            headers=auth_headers(admin),
            json={"first_name": "Ana", "last_name": "G", "email": "ana@centro.eus",
                  "password": NEW, "locale": "ES", "training_center_id": center.id},
        )
        assert created.status_code == 201, created.text
        assert created.json()["linked_accounts"] == [
            {"provider": "isard", "status": "NEEDS_PASSWORD", "syncing": True, "last_error": None}
        ]

    def test_profesor_sin_fila_ni_cola_queda_pendiente(
        self, client: TestClient, admin, teacher, auth_headers
    ) -> None:
        assert self._accounts(client, admin, auth_headers)[teacher.email] == [
            {"provider": "isard", "status": "NEEDS_PASSWORD", "syncing": False, "last_error": None}
        ]

    def test_sin_integracion_no_hay_cuentas(
        self, client: TestClient, admin, teacher, auth_headers, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(linked_accounts, "get_isard_settings", lambda: IsardSettings())
        assert self._accounts(client, admin, auth_headers)[teacher.email] == []


class TestConcurrency:
    """Peticiones simultáneas, cada una en su transacción y su conexión."""

    def test_el_alta_usa_la_cuenta_del_worker_y_encola_la_contrasena(
        self, race_engine: Engine, race_teacher: str, keys: tuple[str, str]
    ) -> None:
        teacher_id = race_teacher
        with Session(race_engine) as worker, Session(race_engine) as api:
            first = linked_accounts.ensure_account(worker, teacher_id)  # sin confirmar aún
            result: dict = {}

            def api_creates() -> None:
                # Lo mismo que el alta de un profesor: encolar su contraseña.
                try:
                    result["queued"] = linked_accounts.queue_password(
                        api, api.get(User, teacher_id), PASSWORD
                    )
                except Exception as exc:  # noqa: BLE001 - se comprueba abajo
                    result["error"] = exc

            thread = threading.Thread(target=api_creates)
            thread.start()
            # La API espera a que el worker confirme (o deshaga) su cuenta.
            thread.join(timeout=0.5)
            assert thread.is_alive()
            worker.commit()
            thread.join(timeout=10)

            assert "error" not in result, result.get("error")
            assert result["queued"] is True
            # Una sola cuenta, la del worker, y la contraseña encolada para él.
            api.expire_all()
            account = api.query(LinkedAccount).filter_by(user_id=teacher_id).one()
            assert account.id == first.id
            assert account.status == LinkedAccountStatus.NEEDS_PASSWORD
            outbox = api.query(PasswordOutbox).filter_by(user_id=teacher_id).one()
            assert unseal(keys[1], outbox.sealed) == PASSWORD

    def test_dos_contrasenas_a_la_vez_dejan_una_fila_con_la_ultima(
        self, race_engine: Engine, race_teacher: str, keys: tuple[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Por ejemplo, un login y un cambio de contraseña del mismo usuario.
        with Session(race_engine) as first, Session(race_engine) as second:
            # La primera petición encola su contraseña, pero aún no confirma.
            monkeypatch.setattr(first, "commit", lambda: None)
            assert linked_accounts.queue_password(first, first.get(User, race_teacher), PASSWORD)
            result: dict = {}

            def second_queues() -> None:
                try:
                    result["queued"] = linked_accounts.queue_password(
                        second, second.get(User, race_teacher), NEW
                    )
                except Exception as exc:  # noqa: BLE001 - se comprueba abajo
                    result["error"] = exc

            thread = threading.Thread(target=second_queues)
            thread.start()
            # La segunda espera a que la primera confirme…
            thread.join(timeout=0.5)
            assert thread.is_alive()
            Session.commit(first)
            thread.join(timeout=10)

            # …y en vez de fallar por la restricción única, deja la suya.
            assert "error" not in result, result.get("error")
            assert result["queued"] is True
            second.expire_all()
            outbox = second.query(PasswordOutbox).filter_by(user_id=race_teacher).one()
            assert unseal(keys[1], outbox.sealed) == NEW
            assert (outbox.attempts, outbox.last_error, outbox.next_attempt_at) == (0, None, None)
