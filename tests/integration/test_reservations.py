"""Reservas y sus correos.

La regla central: un alumno de cualquier centro puede reservar maquetas de
cualquier otro centro. Por eso casi todos los tests usan un alumno de un
centro distinto al de la maqueta.
"""

from conftest import Mailbox, World, expect


def test_student_from_another_center_reserves_and_both_parties_are_notified(
    world: World, mailbox: Mailbox
) -> None:
    owner_center = world.center("IMH (integración)")
    teacher = world.teacher(owner_center)
    student = world.student(world.center("Zubiri-Manteo (integración)"))
    mockup = world.mockup(teacher)
    slot = world.slot(teacher, mockup["id"])

    reservation = world.reserve(student, slot["id"])

    assert reservation["status"] == "CONFIRMED"
    assert reservation["mockup"]["id"] == mockup["id"]
    mine = expect(student.api.get("/reservations/me"), 200)
    assert [r["id"] for r in mine] == [reservation["id"]]

    # Confirmación al alumno y aviso al profesorado del centro de la maqueta.
    mailbox.wait_for(student.email)
    mailbox.wait_for(teacher.email)

    teacher_view = expect(teacher.api.get("/reservations/teacher"), 200)
    assert reservation["id"] in {r["id"] for r in teacher_view}


def test_full_slot_rejects_second_student(world: World) -> None:
    teacher = world.teacher(world.center())
    other_center = world.center()
    first, second = world.student(other_center), world.student(other_center)
    slot = world.slot(teacher, world.mockup(teacher)["id"], capacity=1)

    world.reserve(first, slot["id"])
    response = second.api.post("/reservations", json={"slot_id": slot["id"]})

    assert response.status_code == 409, response.text


def test_student_cancellation_notifies_teacher(world: World, mailbox: Mailbox) -> None:
    teacher = world.teacher(world.center())
    student = world.student(world.center())
    slot = world.slot(teacher, world.mockup(teacher)["id"])
    reservation = world.reserve(student, slot["id"])
    mailbox.wait_for(teacher.email, count=1)  # aviso de la reserva

    expect(student.api.delete(f"/reservations/{reservation['id']}"), 204)

    mailbox.wait_for(teacher.email, count=2)  # + aviso de la cancelación
    [cancelled] = expect(student.api.get("/reservations/me"), 200)
    assert cancelled["status"] == "CANCELLED"


def test_teacher_cancellation_sends_reason_to_student(
    world: World, mailbox: Mailbox
) -> None:
    teacher = world.teacher(world.center())
    student = world.student(world.center())
    slot = world.slot(teacher, world.mockup(teacher)["id"])
    reservation = world.reserve(student, slot["id"])
    mailbox.wait_for(student.email, count=1)  # confirmación
    reason = "Mantenimiento imprevisto de la maqueta"

    expect(
        teacher.api.patch(
            f"/reservations/{reservation['id']}/teacher-cancel", json={"reason": reason}
        ),
        204,
    )

    messages = mailbox.wait_for(student.email, count=2)
    assert any(
        reason in m.html for m in messages
    ), "El correo de cancelación no incluye el motivo"


def test_bulk_slot_cancellation_notifies_every_affected_student(
    world: World, mailbox: Mailbox
) -> None:
    teacher = world.teacher(world.center())
    mockup = world.mockup(teacher)
    students = [world.student(world.center()) for _ in range(2)]
    slots = [world.slot(teacher, mockup["id"], days=3 + i) for i in range(2)]
    for student, slot in zip(students, slots, strict=True):
        world.reserve(student, slot["id"])
        mailbox.wait_for(student.email, count=1)
    reason = "Cierre del taller"

    expect(
        teacher.api.patch(
            f"/mockups/manage/{mockup['id']}/slots/bulk-cancel",
            json={"reason": reason, "slot_ids": [s["id"] for s in slots]},
        ),
        200,
    )

    for student in students:
        messages = mailbox.wait_for(student.email, count=2)
        assert any(reason in m.html for m in messages)
        [reservation] = expect(student.api.get("/reservations/me"), 200)
        assert reservation["status"] == "CANCELLED"


def test_cancelled_slot_cannot_be_reserved(world: World) -> None:
    teacher = world.teacher(world.center())
    student = world.student(world.center())
    mockup = world.mockup(teacher)
    slot = world.slot(teacher, mockup["id"])
    expect(
        teacher.api.patch(
            f"/mockups/manage/{mockup['id']}/slots/{slot['id']}/cancel",
            json={"reason": "Avería"},
        ),
        200,
    )

    response = student.api.post("/reservations", json={"slot_id": slot["id"]})

    assert response.status_code == 404


def _rebook_after(cancel, world: World) -> None:
    """Reservar, anular con ``cancel`` y volver a reservar la misma franja."""
    teacher = world.teacher(world.center())
    student = world.student(world.center())
    slot = world.slot(teacher, world.mockup(teacher)["id"])
    first = world.reserve(student, slot["id"])
    cancel(teacher, student, first["id"])

    again = expect(student.api.post("/reservations", json={"slot_id": slot["id"]}), 201)

    assert again["id"] != first["id"]
    assert again["status"] == "CONFIRMED"
    mine = {r["id"]: r["status"] for r in expect(student.api.get("/reservations/me"), 200)}
    assert mine == {first["id"]: "CANCELLED", again["id"]: "CONFIRMED"}
    # Con una reserva viva en la franja no se reserva otra vez.
    response = student.api.post("/reservations", json={"slot_id": slot["id"]})
    assert response.status_code == 409, response.text


def test_student_books_again_after_cancelling(world: World) -> None:
    def cancel(_teacher, student, reservation_id: str) -> None:
        expect(student.api.delete(f"/reservations/{reservation_id}"), 204)

    _rebook_after(cancel, world)


def test_student_books_again_after_teacher_cancellation(world: World) -> None:
    def cancel(teacher, _student, reservation_id: str) -> None:
        expect(
            teacher.api.patch(
                f"/reservations/{reservation_id}/teacher-cancel", json={"reason": "Avería"}
            ),
            204,
        )

    _rebook_after(cancel, world)
