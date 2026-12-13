"""Tests del orquestador de notificaciones `app.services.notifications` (Fase 2)."""

import pytest
from sqlalchemy.orm import Session

from app.models import Reservation
from app.models.enums import ReservationStatus, Role
from app.services import notifications


@pytest.fixture()
def scenario(db_session: Session, make_center, make_user, make_slot):
    """Centro con profesor, alumno y una reserva confirmada."""
    center = make_center(code="C1")
    teacher = make_user(
        email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
    )
    student = make_user(
        email="alumno@remaket.local", role=Role.STUDENT, training_center_id=center.id
    )
    mockup, slot = make_slot(training_center_id=center.id, created_by_id=teacher.id)
    reservation = Reservation(
        id="res-1",
        mockup_id=mockup.id,
        slot_id=slot.id,
        student_id=student.id,
        status=ReservationStatus.CONFIRMED,
    )
    db_session.add(reservation)
    db_session.commit()
    db_session.refresh(reservation)
    return {"center": center, "teacher": teacher, "student": student,
            "mockup": mockup, "slot": slot, "reservation": reservation}


class TestNotifyReservationConfirmed:
    def test_envia_confirmacion_al_alumno_y_aviso_al_profesor(
        self, db_session: Session, scenario, monkeypatch
    ) -> None:
        calls: list[str] = []
        monkeypatch.setattr(
            notifications, "send_reservation_confirmation_email",
            lambda **kw: calls.append(f"student:{kw['to']}"),
        )
        monkeypatch.setattr(
            notifications, "send_teacher_notification_email",
            lambda **kw: calls.append(f"teacher:{kw['to']}"),
        )

        notifications.notify_reservation_confirmed(
            db_session, scenario["reservation"], scenario["student"]
        )

        assert "student:alumno@remaket.local" in calls
        assert "teacher:profe@remaket.local" in calls

    def test_no_propaga_el_error_si_falla_el_envio(
        self, db_session: Session, scenario, monkeypatch
    ) -> None:
        def _boom(**kwargs):
            raise RuntimeError("SMTP caído")

        monkeypatch.setattr(notifications, "send_reservation_confirmation_email", _boom)
        monkeypatch.setattr(notifications, "send_teacher_notification_email", _boom)

        # No debe lanzar: el envío es best-effort
        notifications.notify_reservation_confirmed(
            db_session, scenario["reservation"], scenario["student"]
        )

    def test_no_falla_si_no_hay_profesores(
        self, db_session: Session, scenario, monkeypatch
    ) -> None:
        monkeypatch.setattr(
            notifications, "send_reservation_confirmation_email", lambda **kw: None
        )
        monkeypatch.setattr(
            notifications, "teachers_of_center", lambda db, center_id: []
        )
        notifications.notify_reservation_confirmed(
            db_session, scenario["reservation"], scenario["student"]
        )


class TestNotifyStudentCancelled:
    def test_envia_el_aviso_al_alumno(self, scenario, monkeypatch) -> None:
        captured: dict = {}
        monkeypatch.setattr(
            notifications, "send_cancellation_notification_to_student",
            lambda **kw: captured.update(kw),
        )
        notifications.notify_student_cancelled(scenario["reservation"], "Motivo")
        assert captured["to"] == "alumno@remaket.local"
        assert captured["reason"] == "Motivo"

    def test_no_propaga_errores(self, scenario, monkeypatch) -> None:
        def _boom(**kwargs):
            raise RuntimeError("fallo")

        monkeypatch.setattr(
            notifications, "send_cancellation_notification_to_student", _boom
        )
        notifications.notify_student_cancelled(scenario["reservation"], None)

    def test_many_notifica_a_todas(self, scenario, monkeypatch) -> None:
        calls: list[str] = []
        monkeypatch.setattr(
            notifications, "send_cancellation_notification_to_student",
            lambda **kw: calls.append(kw["to"]),
        )
        notifications.notify_student_cancelled_many(
            [scenario["reservation"], scenario["reservation"]], "Motivo"
        )
        assert len(calls) == 2


class TestNotifyTeachersStudentCancelled:
    def test_notifica_a_los_profesores_del_centro(
        self, db_session: Session, scenario, monkeypatch
    ) -> None:
        captured: dict = {}
        monkeypatch.setattr(
            notifications, "send_cancellation_notification_to_teachers",
            lambda **kw: captured.update(kw),
        )
        notifications.notify_teachers_student_cancelled(
            db_session, scenario["reservation"]
        )
        assert captured["teachers"][0][0] == "profe@remaket.local"
        assert captured["student_email"] == "alumno@remaket.local"

    def test_no_envia_si_no_hay_profesores(
        self, db_session: Session, scenario, monkeypatch
    ) -> None:
        called = False

        def _spy(**kwargs):
            nonlocal called
            called = True

        monkeypatch.setattr(
            notifications, "send_cancellation_notification_to_teachers", _spy
        )
        monkeypatch.setattr(notifications, "teachers_of_center", lambda db, cid: [])
        notifications.notify_teachers_student_cancelled(
            db_session, scenario["reservation"]
        )
        assert called is False


class TestSendVmAccess:
    def test_envia_el_acceso_a_la_vm(self, scenario, monkeypatch) -> None:
        captured: dict = {}
        monkeypatch.setattr(
            notifications, "send_vm_ready_email", lambda **kw: captured.update(kw)
        )
        notifications.send_vm_access(
            scenario["reservation"], "https://vm.local", "https://mockup.local"
        )
        assert captured["vm_url"] == "https://vm.local"
        assert captured["mockup_url"] == "https://mockup.local"
        assert captured["to"] == "alumno@remaket.local"

    def test_propaga_los_errores(self, scenario, monkeypatch) -> None:
        # El worker reintenta el envío y, si no lo consigue, avisa al profesorado.
        def _boom(**kwargs):
            raise RuntimeError("fallo")

        monkeypatch.setattr(notifications, "send_vm_ready_email", _boom)
        with pytest.raises(RuntimeError):
            notifications.send_vm_access(scenario["reservation"], "u", "m")
