"""Tests de integración de los endpoints de usuarios.

Cubren el refactor de Fase 1: `ensure_email_available`, `ensure_same_center`
y `change_student_password` en el service (ya no en el router).
"""

from fastapi.testclient import TestClient

from app.models.enums import Role

VALID_PASSWORD = "ChangeMe123!"
NEW_PASSWORD = "NuevaPass1!"


def _create_body(**overrides) -> dict:
    body = {
        "first_name": "Ana",
        "last_name": "García",
        "email": "ana@remaket.local",
        "password": VALID_PASSWORD,
        "locale": "ES",
    }
    body.update(overrides)
    return body


class TestGetMe:
    def test_devuelve_el_usuario_autenticado(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        user = make_user(email="yo@remaket.local", role=Role.STUDENT)
        response = client.get("/users/me", headers=auth_headers(user))
        assert response.status_code == 200
        assert response.json()["email"] == "yo@remaket.local"

    def test_sin_token_devuelve_401(self, client: TestClient) -> None:
        assert client.get("/users/me").status_code == 401


class TestAdminUserManagement:
    def test_admin_lista_todos_los_usuarios(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        make_user(email="profe@remaket.local", role=Role.TEACHER)
        response = client.get("/users/manage", headers=auth_headers(admin))
        assert response.status_code == 200
        assert len(response.json()) == 2

    def test_profesor_no_puede_listar_usuarios(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        teacher = make_user(email="profe@remaket.local", role=Role.TEACHER)
        response = client.get("/users/manage", headers=auth_headers(teacher))
        assert response.status_code == 403

    def test_admin_crea_usuario(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.post(
            "/users/manage",
            headers=auth_headers(admin),
            json=_create_body(role="TEACHER"),
        )
        assert response.status_code == 201
        assert response.json()["email"] == "ana@remaket.local"

    def test_crear_usuario_con_email_duplicado_devuelve_409(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        make_user(email="duplicado@remaket.local", role=Role.STUDENT)
        response = client.post(
            "/users/manage",
            headers=auth_headers(admin),
            json=_create_body(email="DUPLICADO@remaket.local", role="TEACHER"),
        )
        assert response.status_code == 409

    def test_crear_usuario_con_password_debil_devuelve_422(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.post(
            "/users/manage",
            headers=auth_headers(admin),
            json=_create_body(password="debil", role="TEACHER"),
        )
        assert response.status_code == 422

    def test_actualizar_usuario_inexistente_devuelve_404(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.patch(
            "/users/manage/no-existe",
            headers=auth_headers(admin),
            json={
                "first_name": "X",
                "last_name": "Y",
                "email": "x@remaket.local",
                "role": "STUDENT",
                "locale": "ES",
                "is_active": True,
            },
        )
        assert response.status_code == 404

    def test_actualizar_usuario_con_email_de_otro_devuelve_409(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        target = make_user(email="target@remaket.local", role=Role.STUDENT)
        make_user(email="ocupado@remaket.local", role=Role.STUDENT)
        response = client.patch(
            f"/users/manage/{target.id}",
            headers=auth_headers(admin),
            json={
                "first_name": "X",
                "last_name": "Y",
                "email": "ocupado@remaket.local",
                "role": "STUDENT",
                "locale": "ES",
                "is_active": True,
            },
        )
        assert response.status_code == 409


class TestStudentManagement:
    def test_profesor_crea_alumno_en_su_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        response = client.post(
            "/users/students", headers=auth_headers(teacher), json=_create_body()
        )
        assert response.status_code == 201
        body = response.json()
        assert body["role"] == "STUDENT"
        assert body["training_center_id"] == center.id
        # El service marca must_change_password=True al crear el alumno y el
        # mapper `user_to_managed` lo serializa correctamente.
        assert body["must_change_password"] is True

    def test_profesor_no_actualiza_alumno_de_otro_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        c1 = make_center(name="Uno", code="UNO")
        c2 = make_center(name="Dos", code="DOS")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=c1.id
        )
        student = make_user(
            email="ajeno@remaket.local", role=Role.STUDENT, training_center_id=c2.id
        )
        response = client.patch(
            f"/users/students/{student.id}",
            headers=auth_headers(teacher),
            json={
                "first_name": "A",
                "last_name": "B",
                "email": "ajeno@remaket.local",
                "role": "STUDENT",
                "locale": "ES",
                "is_active": True,
            },
        )
        assert response.status_code == 403

    def test_profesor_cambia_password_de_su_alumno(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=center.id
        )
        response = client.patch(
            f"/users/students/{student.id}/password",
            headers=auth_headers(teacher),
            json={"new_password": NEW_PASSWORD},
        )
        assert response.status_code == 204

        login = client.post(
            "/auth/login", json={"email": "alumno@remaket.local", "password": NEW_PASSWORD}
        )
        assert login.status_code == 200

    def test_cambiar_password_de_alumno_ajeno_devuelve_403(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        c1 = make_center(name="Uno", code="UNO")
        c2 = make_center(name="Dos", code="DOS")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=c1.id
        )
        student = make_user(
            email="ajeno@remaket.local", role=Role.STUDENT, training_center_id=c2.id
        )
        response = client.patch(
            f"/users/students/{student.id}/password",
            headers=auth_headers(teacher),
            json={"new_password": NEW_PASSWORD},
        )
        assert response.status_code == 403

    def test_cambiar_password_de_alumno_inexistente_devuelve_404(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        response = client.patch(
            "/users/students/no-existe/password",
            headers=auth_headers(teacher),
            json={"new_password": NEW_PASSWORD},
        )
        assert response.status_code == 404


class TestPasswordChange:
    def test_usuario_cambia_su_password(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        user = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, password=VALID_PASSWORD
        )
        response = client.post(
            "/users/me/password",
            headers=auth_headers(user),
            json={"current_password": VALID_PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 204

    def test_password_actual_incorrecta_devuelve_400(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        user = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, password=VALID_PASSWORD
        )
        response = client.post(
            "/users/me/password",
            headers=auth_headers(user),
            json={"current_password": "Incorrecta1!", "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 400

    def test_force_change_sin_flag_activo_devuelve_403(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        user = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, must_change_password=False
        )
        response = client.post(
            "/users/me/force-change-password",
            headers=auth_headers(user),
            json={"new_password": NEW_PASSWORD},
        )
        assert response.status_code == 403

    def test_force_change_con_flag_activo_funciona(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        user = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, must_change_password=True
        )
        response = client.post(
            "/users/me/force-change-password",
            headers=auth_headers(user),
            json={"new_password": NEW_PASSWORD},
        )
        assert response.status_code == 204
