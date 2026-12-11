"""Tests del modelo unificado de recursos (`MockupResource`).

Verifican que la unificación de materials/practices/examples/teaching_resources
en una sola tabla discriminada por `kind` mantiene el contrato observable
del API (los cuatro buckets por separado) y que un nuevo `kind` puede
añadirse sin tocar el resto del sistema.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Mockup, MockupResource, MockupResourceTranslation, User
from app.models.enums import Language, MaterialType, ResourceKind, Role


def _resource(kind: ResourceKind, *, language: Language = Language.ES) -> MockupResource:
    resource = MockupResource(id=f"res-{kind.value}", mockup_id="m1", kind=kind, position=0)
    resource.translations = [
        MockupResourceTranslation(
            id=f"tr-{kind.value}",
            language=language,
            title=f"Título {kind.value}",
            description="Descripción",
        )
    ]
    return resource


@pytest.fixture()
def owner(make_center, make_user) -> User:
    """Profesor (y su centro) al que pertenecen las maquetas de los tests."""
    return make_user(role=Role.TEACHER, training_center_id=make_center().id)


class TestMockupResourceModel:
    def test_las_vistas_por_tipo_filtran_por_kind(self, db_session: Session, owner: User) -> None:
        mockup = Mockup(
            id="m1",
            name="Maqueta",
            slug="maqueta",
            training_center_id=owner.training_center_id,
            created_by_id=owner.id,
        )
        mockup.resources = [
            _resource(ResourceKind.MATERIAL),
            _resource(ResourceKind.PRACTICE),
            _resource(ResourceKind.EXAMPLE),
            _resource(ResourceKind.TEACHING_RESOURCE),
        ]
        db_session.add(mockup)
        db_session.commit()

        db_session.refresh(mockup)
        assert [r.kind for r in mockup.materials] == [ResourceKind.MATERIAL]
        assert [r.kind for r in mockup.practices] == [ResourceKind.PRACTICE]
        assert [r.kind for r in mockup.examples] == [ResourceKind.EXAMPLE]
        assert [r.kind for r in mockup.teaching_resources] == [
            ResourceKind.TEACHING_RESOURCE
        ]

    def test_las_vistas_por_tipo_estan_ordenadas_por_position(self, db_session: Session, owner: User) -> None:
        mockup = Mockup(
            id="m2",
            name="Maqueta",
            slug="maqueta-2",
            training_center_id=owner.training_center_id,
            created_by_id=owner.id,
        )
        for i in (2, 0, 1):
            r = MockupResource(
                id=f"r{i}", mockup_id="m2", kind=ResourceKind.MATERIAL, position=i
            )
            db_session.add(r)
        db_session.add(mockup)
        db_session.commit()

        db_session.refresh(mockup)
        assert [r.position for r in mockup.materials] == [0, 1, 2]

    def test_un_solo_kind_no_expone_columnas_del_otro(self, db_session: Session, owner: User) -> None:
        material = _resource(ResourceKind.MATERIAL)
        material.translations[0].resource_type = MaterialType.PDF
        material.translations[0].url = "https://files.local/a.pdf"
        practice = _resource(ResourceKind.PRACTICE)
        practice.translations[0].pdf_url = "https://files.local/p.pdf"

        mockup = Mockup(
            id="m3",
            name="Maqueta",
            slug="maqueta-3",
            training_center_id=owner.training_center_id,
            created_by_id=owner.id,
        )
        mockup.resources = [material, practice]
        db_session.add(mockup)
        db_session.commit()

        db_session.refresh(mockup)
        assert mockup.materials[0].translations[0].resource_type == MaterialType.PDF
        assert mockup.materials[0].translations[0].pdf_url is None
        assert mockup.practices[0].translations[0].pdf_url == "https://files.local/p.pdf"
        assert mockup.practices[0].translations[0].resource_type is None

    def test_borrar_la_maqueta_elimina_sus_recursos(self, db_session: Session, owner: User) -> None:
        mockup = Mockup(
            id="m4",
            name="Maqueta",
            slug="maqueta-4",
            training_center_id=owner.training_center_id,
            created_by_id=owner.id,
        )
        mockup.resources = [_resource(ResourceKind.MATERIAL)]
        db_session.add(mockup)
        db_session.commit()

        db_session.delete(mockup)
        db_session.commit()

        assert db_session.query(MockupResource).count() == 0
        assert db_session.query(MockupResourceTranslation).count() == 0


class TestUnifiedResourcesApi:
    """El API sigue exponiendo los cuatro buckets como antes de unificar."""

    def test_los_cuatro_tipos_se_guardan_y_devuelven_por_separado(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        payload = {
            "translations": [
                {
                    "language": "ES",
                    "name": "Maqueta",
                    "short_description": "corta",
                    "description": "larga",
                }
            ],
            "is_published": True,
            "materials": [
                {
                    "translations": [
                        {
                            "language": "ES",
                            "title": "Material",
                            "description": None,
                            "type": "URL",
                            "url": "https://mat.local",
                        }
                    ]
                }
            ],
            "practices": [
                {
                    "translations": [
                        {
                            "language": "ES",
                            "title": "Práctica",
                            "description": "d",
                            "pdf_url": "https://pdf.local/p",
                        }
                    ]
                }
            ],
            "examples": [
                {
                    "translations": [
                        {
                            "language": "ES",
                            "title": "Ejemplo",
                            "description": "d",
                            "pdf_url": "https://pdf.local/e",
                        }
                    ]
                }
            ],
            "teaching_resources": [
                {
                    "translations": [
                        {
                            "language": "ES",
                            "title": "Recurso",
                            "description": "d",
                            "pdf_url": "https://pdf.local/r",
                        }
                    ]
                }
            ],
        }

        created = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=payload
        ).json()

        assert len(created["materials"]) == 1
        assert len(created["practices"]) == 1
        assert len(created["examples"]) == 1
        assert len(created["teaching_resources"]) == 1
        # El material conserva `type`/`url`; los documentos conservan `pdf_url`.
        assert created["materials"][0]["translations"][0]["type"] == "URL"
        assert created["materials"][0]["translations"][0]["url"] == "https://mat.local"
        assert created["practices"][0]["translations"][0]["pdf_url"] == "https://pdf.local/p"
        assert created["examples"][0]["translations"][0]["pdf_url"] == "https://pdf.local/e"
        assert (
            created["teaching_resources"][0]["translations"][0]["pdf_url"]
            == "https://pdf.local/r"
        )

        # El detalle público omite teaching_resources pero mantiene el resto.
        public = client.get(f"/mockups/public/{created['slug']}").json()
        assert len(public["materials"]) == 1
        assert len(public["practices"]) == 1
        assert len(public["examples"]) == 1
        assert "teaching_resources" not in public

        # El endpoint específico del profesorado sigue sirviendo los recursos docentes.
        teacher_view = client.get(
            f"/mockups/teacher/{created['slug']}/teaching-resources",
            headers=auth_headers(teacher),
        ).json()
        assert len(teacher_view) == 1
        assert teacher_view[0]["translations"][0]["title"] == "Recurso"
