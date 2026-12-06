"""Suplantación: la administración actúa como otro usuario sin su contraseña."""

from conftest import PASSWORD, Api, World, expect


def impersonate(admin: Api, user_id: str) -> Api:
    data = expect(admin.post(f"/auth/impersonate/{user_id}"), 200)
    assert data["expires_at"]
    return Api(data["access_token"])


def test_admin_acts_as_teacher_with_teacher_permissions(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)

    as_teacher = impersonate(world.admin, teacher.id)

    me = expect(as_teacher.get("/users/me"), 200)
    assert me["email"] == teacher.email
    students = expect(as_teacher.get("/users/students"), 200)
    assert student.email in [s["email"] for s in students]
    # El token es del profesor: la administración queda fuera de su alcance.
    assert as_teacher.get("/users/manage").status_code == 403

    expect(as_teacher.delete("/auth/impersonate"), 204)


def test_admin_acts_as_student_and_can_reserve(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    mockup = world.mockup(teacher)
    slot = world.slot(teacher, mockup["id"])

    as_student = impersonate(world.admin, student.id)
    created = expect(as_student.post("/reservations", json={"slot_id": slot["id"]}), 201)

    # La reserva es del alumno: la ve en su propia sesión.
    reservations = expect(student.api.get("/reservations/me"), 200)
    assert [r["id"] for r in reservations] == [created["id"]]


def test_identity_changes_are_blocked_while_impersonating(world: World) -> None:
    teacher = world.teacher(world.center())
    as_teacher = impersonate(world.admin, teacher.id)

    assert as_teacher.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "Suplantada-2026!"},
    ).status_code == 403
    assert as_teacher.post(
        "/users/me/linked-accounts/isard/sync", json={"password": PASSWORD}
    ).status_code == 403
    # La contraseña sigue siendo la suya.
    expect(Api().post("/auth/login", json={"email": teacher.email, "password": PASSWORD}), 200)


def test_only_admins_impersonate_and_never_another_admin(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    other_admin = world.user("ADMIN", center)

    assert teacher.api.post(f"/auth/impersonate/{student.id}").status_code == 403
    assert world.admin.post(f"/auth/impersonate/{other_admin.id}").status_code == 403

    # Ni encadenar: quien suplanta no puede volver a suplantar.
    as_teacher = impersonate(world.admin, teacher.id)
    assert as_teacher.post(f"/auth/impersonate/{student.id}").status_code == 403
