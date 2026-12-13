"""Permisos por rol y por centro."""

import time

from conftest import Api, World, expect


def test_student_cannot_manage_mockups(world: World) -> None:
    student = world.student(world.center())
    response = student.api.post("/mockups/manage", json={"translations": []})
    assert response.status_code == 403


def test_teacher_cannot_manage_users_or_centers(world: World) -> None:
    teacher = world.teacher(world.center())
    assert teacher.api.get("/users/manage").status_code == 403
    assert (
        teacher.api.post(
            "/training-centers", json={"name": "X", "code": "X"}
        ).status_code
        == 403
    )


def test_teacher_cannot_edit_mockup_of_another_center(world: World) -> None:
    owner = world.teacher(world.center())
    outsider = world.teacher(world.center())
    mockup = world.mockup(owner)

    assert outsider.api.get(f"/mockups/manage/{mockup['id']}").status_code in (403, 404)
    # Cuerpo completo y válido: así el rechazo solo puede deberse a los permisos.
    translations = [
        {k: t[k] for k in ("language", "name", "short_description", "description")}
        for t in mockup["translations"]
    ]
    response = outsider.api.patch(
        f"/mockups/manage/{mockup['id']}",
        json={"translations": translations, "is_published": False},
    )
    assert response.status_code in (403, 404)
    # La maqueta sigue publicada.
    assert (
        expect(owner.api.get(f"/mockups/manage/{mockup['id']}"), 200)["is_published"]
        is True
    )


def test_teacher_cannot_delete_mockup_of_another_center(world: World) -> None:
    owner = world.teacher(world.center())
    outsider = world.teacher(world.center())
    mockup = world.mockup(owner)

    assert outsider.api.delete(f"/mockups/manage/{mockup['id']}").status_code in (
        403,
        404,
    )
    expect(owner.api.get(f"/mockups/manage/{mockup['id']}"), 200)


def test_teacher_cannot_add_slots_to_mockup_of_another_center(world: World) -> None:
    owner = world.teacher(world.center())
    outsider = world.teacher(world.center())
    mockup = world.mockup(owner)

    response = outsider.api.post(
        f"/mockups/manage/{mockup['id']}/slots",
        json={
            "starts_at": "2030-01-10T10:00:00+00:00",
            "ends_at": "2030-01-10T11:00:00+00:00",
        },
    )

    assert response.status_code in (403, 404)


def test_teacher_cannot_cancel_reservation_of_another_center(world: World) -> None:
    owner = world.teacher(world.center())
    outsider = world.teacher(world.center())
    student = world.student(world.center())
    slot = world.slot(owner, world.mockup(owner)["id"])
    reservation = world.reserve(student, slot["id"])

    response = outsider.api.patch(
        f"/reservations/{reservation['id']}/teacher-cancel",
        json={"reason": "Intento ajeno"},
    )

    assert response.status_code in (403, 404)
    [still] = expect(student.api.get("/reservations/me"), 200)
    assert still["status"] == "CONFIRMED"


def test_server_hooks_are_gone(world: World, anonymous: Api) -> None:
    # Los antiguos hooks de los servidores de los centros (/server/*) ya no
    # existen, ni siquiera con la clave por defecto que aceptaban.
    mockup = world.mockup(world.teacher(world.center()))
    headers = {
        "X-API-Key": "change-me-in-production",
        "X-Timestamp": str(int(time.time())),
    }
    check = anonymous.get(
        f"/server/check-reservation/{mockup['id']}", headers=headers
    )
    assert check.status_code == 404
    send = anonymous.post(
        "/server/send-vm-email",
        headers=headers,
        json={"mockup_id": mockup["id"], "vm_url": "https://example.com"},
    )
    assert send.status_code == 404
