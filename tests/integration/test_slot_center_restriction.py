"""Restricción opcional de un hueco a centros concretos (migración 010).

Por defecto un hueco está abierto a alumnos de cualquier centro (ver
test_reservations.py). El profesor puede, opcionalmente, limitar un hueco a
uno o varios centros; estos tests cubren solo ese caso explícito.
"""

from conftest import World, expect


def test_restricted_slot_accepts_students_from_allowed_centers(world: World) -> None:
    teacher = world.teacher(world.center())
    allowed_center = world.center()
    student = world.student(allowed_center)
    slot = world.slot(
        teacher, world.mockup(teacher)["id"], allowed_center_ids=[allowed_center]
    )

    assert [c["id"] for c in slot["allowed_centers"]] == [allowed_center]
    reservation = world.reserve(student, slot["id"])
    assert reservation["status"] == "CONFIRMED"


def test_restricted_slot_rejects_students_from_other_centers(world: World) -> None:
    teacher = world.teacher(world.center())
    allowed_center = world.center()
    outsider = world.student(world.center())
    slot = world.slot(
        teacher, world.mockup(teacher)["id"], allowed_center_ids=[allowed_center]
    )

    response = outsider.api.post("/reservations", json={"slot_id": slot["id"]})

    assert response.status_code == 403
    assert expect(outsider.api.get("/reservations/me"), 200) == []
