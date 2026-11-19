"""Estadísticas del administrador sobre el stack real (PostgreSQL)."""

from conftest import Api, World, expect


def test_statistics_break_down_reservations_by_mockup(world: World, admin: Api) -> None:
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    slot = world.slot(teacher, mockup["id"], capacity=2)
    for student in (world.student(world.center()), world.student(world.center())):
        world.reserve(student, slot["id"])

    stats = expect(
        admin.get("/mockups/admin/statistics", params={"mockup_id": mockup["id"]}), 200
    )

    [row] = stats["reservations_by_mockup"]
    assert row["mockup_id"] == mockup["id"]
    assert row["reservation_count"] == 2
    assert row["slot_count"] == 1
    assert row["training_center_name"] == mockup["training_center_name"]
    [center_row] = stats["reservations_by_center"]
    assert center_row["center_id"] == center
    assert center_row["reservation_count"] == 2
