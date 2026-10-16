"""Tests de los guards de dominio en `app.policies` (Fase 1)."""

import pytest
from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import TrainingCenter, User
from app.models.enums import Role
from app.policies import (
    ensure_email_available,
    ensure_same_center,
    find_user_by_email,
    get_or_404,
)


class TestGetOr404:
    def test_devuelve_la_entidad_cuando_existe(
        self, db_session: Session, make_center
    ) -> None:
        center = make_center(code="C1")
        assert get_or_404(db_session, TrainingCenter, center.id, "no") is center

    def test_lanza_not_found_cuando_no_existe(self, db_session: Session) -> None:
        with pytest.raises(NotFoundError) as exc:
            get_or_404(db_session, TrainingCenter, "inexistente", "Centro no encontrado")
        assert exc.value.status_code == 404
        assert exc.value.detail == "Centro no encontrado"


class TestFindUserByEmail:
    def test_encuentra_ignorando_mayusculas_y_espacios(
        self, db_session: Session, make_user
    ) -> None:
        make_user(email="alumno@remaket.local")
        found = find_user_by_email(db_session, "  ALUMNO@Remaket.LOCAL ")
        assert found is not None
        assert found.email == "alumno@remaket.local"

    def test_devuelve_none_si_no_existe(self, db_session: Session) -> None:
        assert find_user_by_email(db_session, "nadie@remaket.local") is None


class TestEnsureEmailAvailable:
    def test_no_lanza_si_el_email_es_libre(self, db_session: Session) -> None:
        ensure_email_available(db_session, "libre@remaket.local")

    def test_lanza_conflicto_si_ya_existe(
        self, db_session: Session, make_user
    ) -> None:
        make_user(email="ocupado@remaket.local")
        with pytest.raises(ConflictError) as exc:
            ensure_email_available(db_session, "ocupado@remaket.local")
        assert exc.value.status_code == 409

    def test_permite_el_propio_usuario_con_exclude_user_id(
        self, db_session: Session, make_user
    ) -> None:
        user = make_user(email="yo@remaket.local")
        ensure_email_available(db_session, "yo@remaket.local", exclude_user_id=user.id)

    def test_lanza_si_el_email_es_de_otro_usuario(
        self, db_session: Session, make_user
    ) -> None:
        make_user(email="otro@remaket.local")
        mine = make_user(email="mio@remaket.local")
        with pytest.raises(ConflictError):
            ensure_email_available(
                db_session, "otro@remaket.local", exclude_user_id=mine.id
            )


class TestEnsureSameCenter:
    def test_no_lanza_si_comparten_centro(
        self, db_session: Session, make_center, make_user
    ) -> None:
        center = make_center(code="SHARED")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        student = make_user(email="s@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        ensure_same_center(teacher, student)

    def test_lanza_forbidden_si_son_de_centros_distintos(
        self, db_session: Session, make_center, make_user
    ) -> None:
        c1 = make_center(name="Uno", code="UNO")
        c2 = make_center(name="Dos", code="DOS")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=c1.id)
        student = make_user(email="s@remaket.local", role=Role.STUDENT, training_center_id=c2.id)
        with pytest.raises(ForbiddenError) as exc:
            ensure_same_center(teacher, student)
        assert exc.value.status_code == 403

    def test_lanza_si_el_alumno_no_tiene_centro(
        self, db_session: Session, make_center, make_user
    ) -> None:
        center = make_center(code="SOLO")
        teacher: User = make_user(
            email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        student = make_user(email="s@remaket.local", role=Role.STUDENT)
        with pytest.raises(ForbiddenError):
            ensure_same_center(teacher, student)
