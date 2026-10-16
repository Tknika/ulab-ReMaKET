"""Tests de los mappers de usuario `app.mappers` (Fase 3)."""

from sqlalchemy.orm import Session

from app.mappers import user_to_auth, user_to_managed
from app.models.enums import Language, Role


class TestUserToAuth:
    def test_mapea_los_campos_basicos(self, db_session: Session, make_user) -> None:
        user = make_user(
            email="ana@remaket.local",
            role=Role.TEACHER,
            first_name="Ana",
            last_name="García",
            locale=Language.EU,
        )
        dto = user_to_auth(user)
        assert dto.id == user.id
        assert dto.first_name == "Ana"
        assert dto.last_name == "García"
        assert dto.email == "ana@remaket.local"
        assert dto.role == Role.TEACHER
        assert dto.locale == Language.EU

    def test_incluye_must_change_password(self, db_session: Session, make_user) -> None:
        user = make_user(email="a@remaket.local", must_change_password=True)
        assert user_to_auth(user).must_change_password is True

    def test_training_center_name_es_none_sin_centro(
        self, db_session: Session, make_user
    ) -> None:
        user = make_user(email="a@remaket.local")
        dto = user_to_auth(user)
        assert dto.training_center_id is None
        assert dto.training_center_name is None

    def test_incluye_el_nombre_del_centro(
        self, db_session: Session, make_center, make_user
    ) -> None:
        center = make_center(name="Centro Norte", code="NORTE")
        user = make_user(email="a@remaket.local", training_center_id=center.id)
        dto = user_to_auth(user)
        assert dto.training_center_id == center.id
        assert dto.training_center_name == "Centro Norte"


class TestUserToManaged:
    def test_mapea_los_campos_de_gestion(self, db_session: Session, make_user) -> None:
        user = make_user(email="b@remaket.local", role=Role.ADMIN, is_active=False)
        dto = user_to_managed(user)
        assert dto.id == user.id
        assert dto.role == Role.ADMIN
        assert dto.is_active is False
        assert dto.created_at == user.created_at

    def test_incluye_must_change_password(self, db_session: Session, make_user) -> None:
        user = make_user(email="b@remaket.local", must_change_password=True)
        assert user_to_managed(user).must_change_password is True

    def test_incluye_el_nombre_del_centro(
        self, db_session: Session, make_center, make_user
    ) -> None:
        center = make_center(name="Centro Sur", code="SUR")
        user = make_user(email="b@remaket.local", training_center_id=center.id)
        assert user_to_managed(user).training_center_name == "Centro Sur"

    def test_training_center_name_es_none_sin_centro(
        self, db_session: Session, make_user
    ) -> None:
        user = make_user(email="b@remaket.local")
        assert user_to_managed(user).training_center_name is None
