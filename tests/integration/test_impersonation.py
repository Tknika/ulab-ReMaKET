"""Suplantación: la administración (o el profesorado, con sus alumnos y en solo lectura)
actúa como otro usuario sin su contraseña."""

from conftest import PASSWORD, Api, User, World, expect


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


def test_students_cannot_impersonate_and_nobody_impersonates_an_admin(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    other_admin = world.user("ADMIN", center)

    assert student.api.post(f"/auth/impersonate/{world.student(center).id}").status_code == 403
    assert teacher.api.post(f"/auth/impersonate/{other_admin.id}").status_code == 403
    assert world.admin.post(f"/auth/impersonate/{other_admin.id}").status_code == 403

    # Ni encadenar: quien suplanta no puede volver a suplantar.
    as_teacher = impersonate(world.admin, teacher.id)
    assert as_teacher.post(f"/auth/impersonate/{student.id}").status_code == 403


# ─── Profesorado: sus alumnos, en solo lectura ────────────────────────────────


def as_student_of(teacher: User, student: User) -> Api:
    data = expect(teacher.api.post(f"/auth/impersonate/{student.id}"), 200)
    assert data["read_only"] is True
    assert data["user"]["email"] == student.email
    return Api(data["access_token"])


def test_teacher_views_as_own_student_read_only(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    mockup = world.mockup(teacher)
    booked = world.reserve(student, world.slot(teacher, mockup["id"])["id"])
    free_slot = world.slot(teacher, mockup["id"])

    as_student = as_student_of(teacher, student)

    # Ve lo que ve el alumno…
    assert expect(as_student.get("/users/me"), 200)["email"] == student.email
    assert [r["id"] for r in expect(as_student.get("/reservations/me"), 200)] == [booked["id"]]
    # …pero no puede actuar en su nombre: ni reservar, ni cancelar, ni tocar su perfil.
    assert as_student.post("/reservations", json={"slot_id": free_slot["id"]}).status_code == 403
    assert as_student.delete(f"/reservations/{booked['id']}").status_code == 403
    assert as_student.patch(
        "/users/me", json={"first_name": "X", "last_name": "Y", "locale": "EN"}
    ).status_code == 403
    assert as_student.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "Suplantada-2026!"},
    ).status_code == 403
    [mine] = expect(student.api.get("/reservations/me"), 200)
    assert mine["status"] == "CONFIRMED"
    assert expect(student.api.get("/users/me"), 200)["locale"] == "ES"

    # Volver a su sesión sí se puede (registra el fin y revoca el token).
    expect(as_student.delete("/auth/impersonate"), 204)


def test_teacher_cannot_impersonate_students_of_another_center_or_inactive(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    outsider = world.student(world.center())
    colleague = world.teacher(center)
    inactive = world.student(center)
    expect(world.admin.patch(f"/users/manage/{inactive.id}", json=_managed(inactive, is_active=False)), 200)

    assert teacher.api.post(f"/auth/impersonate/{outsider.id}").status_code == 403
    assert teacher.api.post(f"/auth/impersonate/{colleague.id}").status_code == 403
    assert teacher.api.post(f"/auth/impersonate/{inactive.id}").status_code == 409


def test_session_ends_when_the_student_changes_center(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)
    as_student = as_student_of(teacher, student)
    expect(as_student.get("/users/me"), 200)

    expect(
        world.admin.patch(f"/users/manage/{student.id}", json=_managed(student, training_center_id=world.center())),
        200,
    )

    assert as_student.get("/users/me").status_code == 401


def _managed(user: User, **changes: object) -> dict:
    body = {
        "first_name": "Test",
        "last_name": "Student",
        "email": user.email,
        "role": "STUDENT",
        "locale": "ES",
        "training_center_id": user.center_id,
        "is_active": True,
    }
    return body | changes


# ─── Historial (Administración → Suplantaciones) ──────────────────────────────


def test_admin_sees_the_history_with_each_request(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)

    as_student = as_student_of(teacher, student)
    expect(as_student.get("/users/me"), 200)
    # También las rechazadas por ser de solo lectura.
    assert as_student.patch("/users/me", json={"locale": "EN"}).status_code == 403
    expect(as_student.delete("/auth/impersonate"), 204)

    page = expect(world.admin.get("/admin/impersonations", params={"q": student.email}), 200)
    assert page["total"] == 1
    [session] = page["items"]
    assert (session["actor_email"], session["actor_role"]) == (teacher.email, "TEACHER")
    assert (session["user_email"], session["user_role"]) == (student.email, "STUDENT")
    assert session["read_only"] is True
    assert session["ended_at"] is not None
    assert session["request_count"] == 3

    requests = expect(world.admin.get(f"/admin/impersonations/{session['id']}/requests"), 200)
    assert [(r["method"], r["path"]) for r in requests] == [
        ("GET", "/users/me"),
        ("PATCH", "/users/me"),
        ("DELETE", "/auth/impersonate"),
    ]


def test_returning_to_own_session_revokes_the_token(world: World) -> None:
    teacher = world.teacher(world.center())
    as_teacher = impersonate(world.admin, teacher.id)
    expect(as_teacher.get("/users/me"), 200)

    expect(as_teacher.delete("/auth/impersonate"), 204)

    # El token suplantado ya no vale, aunque no haya caducado; la sesión propia, sí.
    assert as_teacher.get("/users/me").status_code == 401
    assert expect(world.admin.get("/users/me"), 200)["role"] == "ADMIN"


def test_only_the_administration_sees_the_history(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    student = world.student(center)

    assert teacher.api.get("/admin/impersonations").status_code == 403
    assert student.api.get("/admin/impersonations").status_code == 403
    # Ni actuando como otro usuario: el token es del suplantado.
    as_teacher = impersonate(world.admin, teacher.id)
    assert as_teacher.get("/admin/impersonations").status_code == 403
