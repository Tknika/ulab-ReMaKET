"""Estadísticas del administrador: totales y desglose por maqueta y por centro."""

from fastapi.testclient import TestClient

from app.models.enums import Role


def _reserve(client: TestClient, headers: dict, slot_id: str) -> None:
    response = client.post("/reservations", json={"slot_id": slot_id}, headers=headers)
    assert response.status_code == 201, response.text


def test_statistics_break_down_reservations_by_mockup_and_center(
    client: TestClient, make_center, make_user, make_slot, auth_headers
) -> None:
    imh = make_center(name="IMH", code="IMH")
    zubiri = make_center(name="Zubiri", code="ZUB")
    admin = make_user(email="admin@x.local", role=Role.ADMIN)
    teacher_imh = make_user(
        email="t1@x.local", role=Role.TEACHER, training_center_id=imh.id
    )
    teacher_zub = make_user(
        email="t2@x.local", role=Role.TEACHER, training_center_id=zubiri.id
    )
    students = [
        make_user(email=f"s{i}@x.local", training_center_id=zubiri.id) for i in range(3)
    ]

    plc, plc_slot = make_slot(
        training_center_id=imh.id, created_by_id=teacher_imh.id, capacity=5, name="PLC"
    )
    robot, robot_slot = make_slot(
        training_center_id=zubiri.id, created_by_id=teacher_zub.id, name="Robot"
    )
    _reserve(client, auth_headers(students[0]), plc_slot.id)
    _reserve(client, auth_headers(students[1]), plc_slot.id)
    _reserve(client, auth_headers(students[2]), robot_slot.id)

    response = client.get("/mockups/admin/statistics", headers=auth_headers(admin))

    assert response.status_code == 200, response.text
    stats = response.json()
    assert stats["total_reservations"] == 3
    assert stats["reservations_by_mockup"] == [
        {
            "mockup_id": plc.id,
            "mockup_name": "PLC",
            "training_center_name": "IMH",
            "reservation_count": 2,
            "slot_count": 1,
        },
        {
            "mockup_id": robot.id,
            "mockup_name": "Robot",
            "training_center_name": "Zubiri",
            "reservation_count": 1,
            "slot_count": 1,
        },
    ]
    assert stats["reservations_by_center"] == [
        {"center_id": imh.id, "center_name": "IMH", "reservation_count": 2},
        {"center_id": zubiri.id, "center_name": "Zubiri", "reservation_count": 1},
    ]


def test_statistics_breakdown_respects_filters(
    client: TestClient, make_center, make_user, make_slot, auth_headers
) -> None:
    imh = make_center(name="IMH", code="IMH")
    zubiri = make_center(name="Zubiri", code="ZUB")
    admin = make_user(email="admin@x.local", role=Role.ADMIN)
    teacher_imh = make_user(
        email="t1@x.local", role=Role.TEACHER, training_center_id=imh.id
    )
    teacher_zub = make_user(
        email="t2@x.local", role=Role.TEACHER, training_center_id=zubiri.id
    )
    student = make_user(email="s@x.local", training_center_id=zubiri.id)
    plc, plc_slot = make_slot(
        training_center_id=imh.id, created_by_id=teacher_imh.id, name="PLC"
    )
    make_slot(training_center_id=zubiri.id, created_by_id=teacher_zub.id, name="Robot")
    _reserve(client, auth_headers(student), plc_slot.id)

    by_center = client.get(
        "/mockups/admin/statistics",
        params={"training_center_id": zubiri.id},
        headers=auth_headers(admin),
    ).json()
    by_mockup = client.get(
        "/mockups/admin/statistics",
        params={"mockup_id": plc.id},
        headers=auth_headers(admin),
    ).json()

    assert [r["mockup_name"] for r in by_center["reservations_by_mockup"]] == ["Robot"]
    assert by_center["reservations_by_mockup"][0]["reservation_count"] == 0
    assert [r["center_name"] for r in by_center["reservations_by_center"]] == ["Zubiri"]
    assert [r["mockup_id"] for r in by_mockup["reservations_by_mockup"]] == [plc.id]
    assert by_mockup["reservations_by_mockup"][0]["reservation_count"] == 1


def test_statistics_require_admin(
    client: TestClient, make_center, make_user, auth_headers
) -> None:
    center = make_center()
    teacher = make_user(
        email="t@x.local", role=Role.TEACHER, training_center_id=center.id
    )
    response = client.get("/mockups/admin/statistics", headers=auth_headers(teacher))
    assert response.status_code == 403
