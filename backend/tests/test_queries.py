"""Tests de los helpers de consulta en `app.queries` (Fase 2)."""

from sqlalchemy.orm import Session

from app.models import Mockup, Reservation, User
from app.models.enums import ReservationStatus, Role
from app.queries import (
    active_reservations_count_by_slot,
    active_reservations_for_slot,
    center_mockup_ids,
    code_exists,
    count_active_reservations_for_slot,
    first_image_url,
    full_name,
    reservations_count_by_mockup,
    slots_count_by_mockup,
    teachers_of_center,
)


def _add_reservation(
    db: Session, mockup: Mockup, slot, student: User, status: ReservationStatus
) -> Reservation:
    from uuid import uuid4

    reservation = Reservation(
        id=str(uuid4()),
        mockup_id=mockup.id,
        slot_id=slot.id,
        student_id=student.id,
        status=status,
    )
    db.add(reservation)
    db.commit()
    return reservation


class TestFirstImageUrl:
    def test_devuelve_none_sin_imagenes(self) -> None:
        assert first_image_url([]) is None

    def test_devuelve_la_de_menor_posicion(self, db_session: Session, make_slot, make_center, make_user) -> None:
        from app.models import MockupImage

        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        mockup, _ = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        db_session.add_all(
            [
                MockupImage(id="img-b", mockup_id=mockup.id, url="b.jpg", position=2),
                MockupImage(id="img-a", mockup_id=mockup.id, url="a.jpg", position=0),
                MockupImage(id="img-c", mockup_id=mockup.id, url="c.jpg", position=1),
            ]
        )
        db_session.commit()
        db_session.refresh(mockup)
        assert first_image_url(mockup.images) == "a.jpg"


class TestFullName:
    def test_une_nombre_y_apellido(self, db_session: Session, make_user) -> None:
        user = make_user(first_name="Ana", last_name="García")
        assert full_name(user) == "Ana García"

    def test_elimina_espacios_sobrantes(self, db_session: Session, make_user) -> None:
        user = make_user(first_name="  Ana  ", last_name="  García ")
        assert full_name(user) == "Ana     García"


class TestCountActiveReservationsForSlot:
    def test_cuenta_solo_las_no_canceladas(
        self, db_session: Session, make_center, make_user, make_slot
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        student_a = make_user(email="a@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        student_b = make_user(email="b@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)

        _add_reservation(db_session, mockup, slot, student_a, ReservationStatus.CONFIRMED)
        assert count_active_reservations_for_slot(db_session, slot.id) == 1

        _add_reservation(db_session, mockup, slot, student_b, ReservationStatus.CANCELLED)
        assert count_active_reservations_for_slot(db_session, slot.id) == 1

    def test_devuelve_cero_sin_reservas(self, db_session: Session, make_center, make_user, make_slot) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        _, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        assert count_active_reservations_for_slot(db_session, slot.id) == 0


class TestActiveReservationsCountBySlot:
    def test_agrupa_en_una_sola_consulta(
        self, db_session: Session, make_center, make_user, make_slot
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        student_a = make_user(email="a@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        student_b = make_user(email="b@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        mockup, slot_a = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        _, slot_b = make_slot(training_center_id=center.id, created_by_id=teacher.id)

        _add_reservation(db_session, mockup, slot_a, student_a, ReservationStatus.CONFIRMED)
        _add_reservation(db_session, mockup, slot_b, student_b, ReservationStatus.CANCELLED)

        counts = active_reservations_count_by_slot(db_session, [slot_a.id, slot_b.id])
        assert counts == {slot_a.id: 1}

    def test_lista_vacia_devuelve_diccionario_vacio(self, db_session: Session) -> None:
        assert active_reservations_count_by_slot(db_session, []) == {}

    def test_slot_sin_reservas_no_aparece(self, db_session: Session, make_center, make_user, make_slot) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        _, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        assert active_reservations_count_by_slot(db_session, [slot.id]) == {}


class TestReservationsCountByMockup:
    def test_cuenta_todas_las_reservas_incluidas_canceladas(
        self, db_session: Session, make_center, make_user, make_slot
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        student_a = make_user(email="a@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        student_b = make_user(email="b@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)

        _add_reservation(db_session, mockup, slot, student_a, ReservationStatus.CONFIRMED)
        _add_reservation(db_session, mockup, slot, student_b, ReservationStatus.CANCELLED)

        assert reservations_count_by_mockup(db_session, [mockup.id]) == {mockup.id: 2}

    def test_lista_vacia(self, db_session: Session) -> None:
        assert reservations_count_by_mockup(db_session, []) == {}


class TestSlotsCountByMockup:
    def test_cuenta_los_huecos(self, db_session: Session, make_center, make_user, make_slot) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        mockup, _ = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        make_slot(training_center_id=center.id, created_by_id=teacher.id)
        assert slots_count_by_mockup(db_session, [mockup.id]) == {mockup.id: 1}

    def test_lista_vacia(self, db_session: Session) -> None:
        assert slots_count_by_mockup(db_session, []) == {}


class TestActiveReservationsForSlot:
    def test_devuelve_solo_activas(self, db_session: Session, make_center, make_user, make_slot) -> None:
        center = make_center(code="C1")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        student_a = make_user(email="a@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        student_b = make_user(email="b@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)

        _add_reservation(db_session, mockup, slot, student_a, ReservationStatus.CONFIRMED)
        _add_reservation(db_session, mockup, slot, student_b, ReservationStatus.CANCELLED)

        active = active_reservations_for_slot(db_session, slot.id)
        assert len(active) == 1
        assert active[0].status == ReservationStatus.CONFIRMED


class TestTeachersOfCenter:
    def test_devuelve_solo_profesores_activos_del_centro(
        self, db_session: Session, make_center, make_user
    ) -> None:
        center = make_center(code="C1")
        other = make_center(name="Otro", code="C2")
        make_user(email="t1@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        make_user(email="t2@remaket.local", role=Role.TEACHER, training_center_id=center.id, is_active=False)
        make_user(email="s@remaket.local", role=Role.STUDENT, training_center_id=center.id)
        make_user(email="t3@remaket.local", role=Role.TEACHER, training_center_id=other.id)

        teachers = teachers_of_center(db_session, center.id)
        assert [t.email for t in teachers] == ["t1@remaket.local"]

    def test_centro_none_devuelve_vacio(self, db_session: Session) -> None:
        assert teachers_of_center(db_session, None) == []


class TestCenterMockupIds:
    def test_devuelve_los_ids_del_centro(self, db_session: Session, make_center, make_user, make_slot) -> None:
        center = make_center(code="C1")
        other = make_center(name="Otro", code="C2")
        teacher = make_user(email="t@remaket.local", role=Role.TEACHER, training_center_id=center.id)
        mockup, _ = make_slot(training_center_id=center.id, created_by_id=teacher.id)
        make_slot(training_center_id=other.id, created_by_id=teacher.id)

        assert center_mockup_ids(db_session, center.id) == [mockup.id]

    def test_centro_none_devuelve_vacio(self, db_session: Session) -> None:
        assert center_mockup_ids(db_session, None) == []


class TestCodeExists:
    def test_detecta_codigo_existente(self, db_session: Session, make_center) -> None:
        make_center(code="EXISTE")
        assert code_exists(db_session, "EXISTE") is True

    def test_devuelve_false_si_no_existe(self, db_session: Session) -> None:
        assert code_exists(db_session, "LIBRE") is False

    def test_excluye_el_propio_centro(self, db_session: Session, make_center) -> None:
        center = make_center(code="PROPIO")
        assert code_exists(db_session, "PROPIO", exclude_center_id=center.id) is False
