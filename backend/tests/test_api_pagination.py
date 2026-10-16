"""Tests de integración de la paginación opcional (Fase 5).

Verifican que añadir `limit`/`offset` no cambia el comportamiento por defecto
y que la paginación funciona en los endpoints de listado.
"""

from fastapi.testclient import TestClient

from app.models.enums import Role


class TestPaginationDefaults:
    """Sin parámetros, los listados devuelven todo (retrocompatible)."""

    def test_centros_sin_paginacion(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        for i in range(5):
            make_center(name=f"Centro {i}", code=f"C{i}")
        response = client.get("/training-centers", headers=auth_headers(admin))
        assert response.status_code == 200
        assert len(response.json()) == 5

    def test_usuarios_sin_paginacion(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        for i in range(4):
            make_user(email=f"u{i}@remaket.local", role=Role.STUDENT)
        response = client.get("/users/manage", headers=auth_headers(admin))
        assert response.status_code == 200
        assert len(response.json()) == 5  # 4 + el admin


class TestPaginationLimit:
    def test_limite_reduce_el_resultado(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        for i in range(5):
            make_center(name=f"Centro {i}", code=f"C{i}")
        response = client.get(
            "/training-centers?limit=2", headers=auth_headers(admin)
        )
        assert response.status_code == 200
        assert len(response.json()) == 2

    def test_offset_desplaza_el_inicio(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        for i in range(5):
            make_center(name=f"Centro {i}", code=f"C{i}")
        todos = client.get("/training-centers", headers=auth_headers(admin)).json()
        desplazados = client.get(
            "/training-centers?offset=2", headers=auth_headers(admin)
        ).json()
        assert len(desplazados) == 3
        assert desplazados[0]["id"] == todos[2]["id"]

    def test_limite_y_offset_combinados(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        for i in range(6):
            make_center(name=f"Centro {i}", code=f"C{i}")
        todos = client.get("/training-centers", headers=auth_headers(admin)).json()
        pagina = client.get(
            "/training-centers?limit=2&offset=2", headers=auth_headers(admin)
        ).json()
        assert len(pagina) == 2
        assert pagina[0]["id"] == todos[2]["id"]
        assert pagina[1]["id"] == todos[3]["id"]

    def test_offset_mas_alla_del_final(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        make_center(code="UNO")
        response = client.get(
            "/training-centers?offset=99", headers=auth_headers(admin)
        )
        assert response.status_code == 200
        assert response.json() == []


class TestPaginationValidation:
    def test_limite_cero_es_invalido(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.get("/users/manage?limit=0", headers=auth_headers(admin))
        assert response.status_code == 422

    def test_limite_negativo_es_invalido(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.get("/users/manage?limit=-1", headers=auth_headers(admin))
        assert response.status_code == 422

    def test_offset_negativo_es_invalido(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.get("/users/manage?offset=-1", headers=auth_headers(admin))
        assert response.status_code == 422

    def test_limite_por_encima_del_maximo_es_invalido(
        self, client: TestClient, make_user, auth_headers
    ) -> None:
        admin = make_user(email="admin@remaket.local", role=Role.ADMIN)
        response = client.get("/users/manage?limit=9999", headers=auth_headers(admin))
        assert response.status_code == 422


class TestPaginationEnOtrosListados:
    def test_maquetas_publicas(
        self, client: TestClient, make_center, make_user, make_slot
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        for i in range(3):
            make_slot(
                training_center_id=center.id,
                created_by_id=teacher.id,
                name=f"Maqueta {i}",
            )
        todos = client.get("/mockups/public").json()
        assert len(todos) == 3
        pagina = client.get("/mockups/public?limit=1").json()
        assert len(pagina) == 1

    def test_reservas_del_alumno(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        student = make_user(email="alumno@remaket.local", role=Role.STUDENT)
        response = client.get("/reservations/me?limit=5", headers=auth_headers(student))
        assert response.status_code == 200
        assert response.json() == []
