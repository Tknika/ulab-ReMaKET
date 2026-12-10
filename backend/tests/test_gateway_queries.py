"""Los listados no hacen una consulta por gateway ni por equipo."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Gateway, MockupDevice, Reservation
from app.models.enums import ReservationStatus, Role


@pytest.fixture()
def grow(make_center, make_user, make_slot, auth_headers, db_session: Session) -> dict:
    center = make_center()
    teacher = make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id)
    student = make_user(email="s@x.local", role=Role.STUDENT, training_center_id=center.id)
    admin = make_user(email="a@x.local", role=Role.ADMIN)

    center_id, teacher_id, student_id = center.id, teacher.id, student.id
    headers = {"teacher": auth_headers(teacher), "student": auth_headers(student), "admin": auth_headers(admin)}

    def add(n: int) -> None:
        mockup, slot = make_slot(training_center_id=center_id, created_by_id=teacher_id, name=f"M{n}")
        db_session.add(Gateway(name=f"g{n}", training_center_id=center_id, mockup_id=mockup.id,
                               published_subnet=f"10.3.{n}.0/24"))
        db_session.add(MockupDevice(mockup_id=mockup.id, name="PLC", ip="192.168.88.10"))
        db_session.add(Reservation(mockup_id=mockup.id, slot_id=slot.id, student_id=student_id,
                                   status=ReservationStatus.CONFIRMED))
        db_session.commit()

    return {"add": add, "headers": headers}


@pytest.mark.parametrize(("path", "who"), [
    ("/mockups/manage", "teacher"),
    ("/gateways/center", "teacher"),
    ("/gateways", "admin"),
    ("/reservations/me", "student"),
])
def test_queries_do_not_grow_with_the_list(
    client: TestClient, grow: dict, db_session: Session, path: str, who: str
) -> None:
    headers = grow["headers"][who]

    def count() -> int:
        db_session.expunge_all()
        seen: list[str] = []

        def record(conn, cursor, statement, *args) -> None:
            seen.append(statement)

        event.listen(db_session.get_bind(), "before_cursor_execute", record)
        response = client.get(path, headers=headers)
        event.remove(db_session.get_bind(), "before_cursor_execute", record)
        assert response.status_code == 200, response.text
        assert len(response.json()) == total
        return len(seen)

    total = 1
    grow["add"](1)
    one = count()
    for total in (2, 3, 4):
        grow["add"](total)
    assert count() == one
