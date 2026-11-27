"""Tests de la plantilla de IsardVDI de las maquetas: catálogo, centros y validación.

El catálogo lo copia el worker a la base de datos (``isard_catalog.sync``); la
API solo lee esa copia. Una plantilla pertenece al centro del profesor que la
creó: su propietario en IsardVDI es la cuenta vinculada de ese profesor.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.integrations.isard import IsardTemplate
from app.models import IsardCatalogTemplate, LinkedAccount, Mockup
from app.models.enums import LinkedAccountStatus, Role
from app.services import isard_catalog
from tests.test_api_reservations import _mockup_payload

NOW = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)


def _tpl(id: str, name: str, owner_id: str | None = "isard-ana", *, description=None, status="Stopped"):
    return IsardTemplate(id=id, name=name, description=description, owner_id=owner_id, status=status)


CATALOG = [
    _tpl("t-plc", "PLC Siemens", description="Laboratorio de automatismos"),
    _tpl("t-cnc", "CNC Fanuc", "isard-benat"),
    _tpl("t-other", "De otro centro", "isard-otro"),
    _tpl("t-worker", "Heredada por el worker", "worker-manager"),
    _tpl("t-new", "En creación", status="CreatingTemplate"),
]


@pytest.fixture()
def catalog(db_session):
    def _load(templates=CATALOG) -> None:
        isard_catalog.sync(db_session, templates, now=NOW)

    _load()
    return _load


@pytest.fixture()
def link(db_session):
    def _link(user, external_id: str) -> None:
        db_session.add(
            LinkedAccount(
                user_id=user.id, provider="isard", external_id=external_id,
                username=user.email, status=LinkedAccountStatus.LINKED,
            )
        )
        db_session.commit()

    return _link


@pytest.fixture()
def center(make_center):
    return make_center(code="TPL")


@pytest.fixture()
def teacher(center, make_user, link):
    ana = make_user(
        email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id,
        first_name="Ana", last_name="García",
    )
    link(ana, "isard-ana")
    benat = make_user(
        email="benat@remaket.local", role=Role.TEACHER, training_center_id=center.id,
        first_name="Beñat", last_name="Etxeberria",
    )
    link(benat, "isard-benat")
    return ana


@pytest.fixture()
def other_teacher(make_center, make_user, link):
    other = make_center(name="Otro centro", code="OTRO")
    user = make_user(email="otro@remaket.local", role=Role.TEACHER, training_center_id=other.id)
    link(user, "isard-otro")
    return user


def _names(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [t["name"] for t in response.json()]


class TestSync:
    def test_solo_guarda_plantillas_listas(self, db_session, catalog) -> None:
        ids = {t.id for t in db_session.query(IsardCatalogTemplate).all()}
        assert ids == {"t-plc", "t-cnc", "t-other", "t-worker"}

    def test_retira_las_que_desaparecen_y_actualiza_el_resto(self, db_session, catalog) -> None:
        catalog([_tpl("t-plc", "PLC Siemens S7-1500", "isard-benat")])
        rows = db_session.query(IsardCatalogTemplate).all()
        assert [(r.id, r.name, r.owner_id) for r in rows] == [
            ("t-plc", "PLC Siemens S7-1500", "isard-benat")
        ]


class TestTemplateListing:
    def test_lista_las_plantillas_del_profesorado_del_centro(
        self, client: TestClient, catalog, teacher, other_teacher, auth_headers
    ) -> None:
        response = client.get("/mockups/manage/isard-templates", headers=auth_headers(teacher))
        assert _names(response) == ["CNC Fanuc", "PLC Siemens"]

    def test_cada_centro_ve_solo_las_suyas(
        self, client: TestClient, catalog, teacher, other_teacher, auth_headers
    ) -> None:
        response = client.get("/mockups/manage/isard-templates", headers=auth_headers(other_teacher))
        assert _names(response) == ["De otro centro"]

    def test_el_autor_se_muestra_con_su_nombre_en_remaket(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        rows = client.get("/mockups/manage/isard-templates", headers=auth_headers(teacher)).json()
        assert {r["name"]: r["owner"] for r in rows} == {
            "PLC Siemens": "Ana García",
            "CNC Fanuc": "Beñat Etxeberria",
        }
        assert set(rows[0]) == {"id", "name", "description", "owner"}

    def test_las_plantillas_sin_profesor_vinculado_no_aparecen(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        names = _names(client.get("/mockups/manage/isard-templates", headers=auth_headers(teacher)))
        assert "Heredada por el worker" not in names

    def test_profesor_sin_centro_no_ve_plantillas(
        self, client: TestClient, catalog, make_user, auth_headers
    ) -> None:
        teacher = make_user(email="p3@remaket.local", role=Role.TEACHER)
        assert _names(client.get("/mockups/manage/isard-templates", headers=auth_headers(teacher))) == []

    def test_catalogo_vacio(self, client: TestClient, teacher, auth_headers) -> None:
        assert _names(client.get("/mockups/manage/isard-templates", headers=auth_headers(teacher))) == []

    @pytest.mark.parametrize("query", ["plc", "SIEMENS", "automatismos", "beñat"])
    def test_busca_por_nombre_descripcion_o_autor_sin_distinguir_mayusculas(
        self, client: TestClient, catalog, teacher, auth_headers, query: str
    ) -> None:
        response = client.get(
            "/mockups/manage/isard-templates", params={"search": query}, headers=auth_headers(teacher)
        )
        assert len(_names(response)) == 1

    def test_la_busqueda_no_salta_el_filtro_de_centro(
        self, client: TestClient, catalog, teacher, other_teacher, auth_headers
    ) -> None:
        response = client.get(
            "/mockups/manage/isard-templates", params={"search": "otro"}, headers=auth_headers(teacher)
        )
        assert _names(response) == []

    def test_el_alumno_no_puede_listar(
        self, client: TestClient, catalog, make_user, center, auth_headers
    ) -> None:
        student = make_user(email="alumno@remaket.local", training_center_id=center.id)
        response = client.get("/mockups/manage/isard-templates", headers=auth_headers(student))
        assert response.status_code == 403

    def test_requiere_autenticacion(self, client: TestClient, catalog) -> None:
        assert client.get("/mockups/manage/isard-templates").status_code == 401


class TestTemplateValidation:
    def _create(self, client, teacher, auth_headers, template_id):
        payload = _mockup_payload()
        payload["isard_template_id"] = template_id
        return client.post("/mockups/manage", headers=auth_headers(teacher), json=payload)

    def test_el_nombre_lo_pone_el_servidor(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        response = self._create(client, teacher, auth_headers, "t-plc")
        assert response.status_code == 201
        assert response.json()["isard_template_id"] == "t-plc"
        assert response.json()["isard_template_name"] == "PLC Siemens"

    def test_el_cliente_no_puede_imponer_el_nombre(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        payload = _mockup_payload()
        payload["isard_template_id"] = "t-plc"
        payload["isard_template_name"] = "Nombre falso"
        response = client.post("/mockups/manage", headers=auth_headers(teacher), json=payload)
        assert response.status_code == 422

    @pytest.mark.parametrize("template_id", ["no-existe", "t-new", "t-other", "t-worker"])
    def test_plantilla_inexistente_no_lista_o_de_otro_centro_se_rechaza(
        self, client: TestClient, catalog, teacher, other_teacher, auth_headers, db_session,
        template_id: str,
    ) -> None:
        response = self._create(client, teacher, auth_headers, template_id)
        assert response.status_code == 400
        assert db_session.query(Mockup).count() == 0

    def test_sin_plantilla_se_puede_crear_la_maqueta(
        self, client: TestClient, teacher, auth_headers
    ) -> None:
        response = self._create(client, teacher, auth_headers, None)
        assert response.status_code == 201
        assert response.json()["isard_template_id"] is None

    def test_identificador_en_blanco_equivale_a_sin_plantilla(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        response = self._create(client, teacher, auth_headers, "   ")
        assert response.status_code == 201
        assert response.json()["isard_template_id"] is None

    def test_cambiar_y_quitar_la_plantilla(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        created = self._create(client, teacher, auth_headers, "t-plc").json()
        payload = _mockup_payload()

        payload["isard_template_id"] = "t-cnc"
        updated = client.patch(
            f"/mockups/manage/{created['id']}", headers=auth_headers(teacher), json=payload
        ).json()
        assert (updated["isard_template_id"], updated["isard_template_name"]) == ("t-cnc", "CNC Fanuc")

        payload["isard_template_id"] = None
        cleared = client.patch(
            f"/mockups/manage/{created['id']}", headers=auth_headers(teacher), json=payload
        ).json()
        assert cleared["isard_template_id"] is None
        assert cleared["isard_template_name"] is None

    def test_editar_otros_campos_conserva_una_plantilla_ya_retirada(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        created = self._create(client, teacher, auth_headers, "t-plc").json()
        catalog([])  # el autor la borra en IsardVDI

        payload = _mockup_payload("Nombre editado")
        payload["isard_template_id"] = "t-plc"  # sin cambios
        response = client.patch(
            f"/mockups/manage/{created['id']}", headers=auth_headers(teacher), json=payload
        )
        assert response.status_code == 200
        assert response.json()["isard_template_name"] == "PLC Siemens"

    def test_la_plantilla_no_se_expone_en_endpoints_publicos(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        created = self._create(client, teacher, auth_headers, "t-plc").json()
        listing = client.get("/mockups/public").json()
        detail = client.get(f"/mockups/public/{created['slug']}").json()
        for body in (*listing, detail):
            assert "isard_template_id" not in body
            assert "isard_template_name" not in body
        assert "t-plc" not in client.get("/mockups/public").text

    def test_campos_antiguos_de_vm_son_rechazados(
        self, client: TestClient, catalog, teacher, auth_headers
    ) -> None:
        for legacy in ("virtual_machine_url", "vm_username", "vm_password"):
            payload = _mockup_payload()
            payload[legacy] = "x"
            response = client.post("/mockups/manage", headers=auth_headers(teacher), json=payload)
            assert response.status_code == 422, legacy
