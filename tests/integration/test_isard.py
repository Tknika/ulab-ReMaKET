"""IsardVDI de extremo a extremo: cuentas, catálogo y máquinas de las reservas.

El stack de desarrollo sustituye IsardVDI por un simulador (``fake_isard.py``)
al que el worker se conecta como Manager de la categoría. Las rutas ``/_test``
del simulador permiten hacer lo que en la realidad haría un profesor dentro de
IsardVDI (crear una plantilla) y consultar sus usuarios.
"""

import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from conftest import FAKE_ISARD_URL, PASSWORD, Api, Mailbox, User, World, expect, extract

#: El worker del stack de desarrollo da una vuelta cada 2 s y repasa el
#: directorio y el catálogo cada 3 s; se deja margen para un CI lento.
WORKER_TIMEOUT = 60

fake = httpx.Client(base_url=FAKE_ISARD_URL, timeout=10)


@pytest.fixture(scope="module", autouse=True)
def _fake_isard_is_up() -> None:
    try:
        fake.get("/health").raise_for_status()
    except httpx.HTTPError as exc:
        pytest.exit(f"El IsardVDI simulado no responde ({exc}). Levanta el stack con `make up`.", 2)


def eventually(check: Callable[[], object], what: str, timeout: float = WORKER_TIMEOUT):
    deadline = time.monotonic() + timeout
    while not (result := check()):
        assert time.monotonic() < deadline, f"Tiempo agotado esperando: {what}"
        time.sleep(0.5)
    return result


def isard_login(username: str, password: str) -> int:
    response = fake.post(
        "/authentication/login",
        params={"provider": "form", "category_id": "remaket"},
        files={"username": (None, username), "password": (None, password)},
    )
    return response.status_code


def isard_user(username: str) -> dict | None:
    response = fake.get(f"/_test/users/{username}")
    return response.json() if response.status_code == 200 else None


def linked(user: User) -> dict:
    [account] = expect(user.api.get("/users/me/linked-accounts"), 200)
    return account


def linked_teacher(world: World, center_id: str | None = None) -> User:
    """Profesor dado de alta por el admin, con su cuenta de IsardVDI ya creada."""
    teacher = world.teacher(center_id or world.center())
    eventually(lambda: linked(teacher)["status"] == "LINKED", "cuenta del profesor vinculada")
    return teacher


def create_template(owner: User, name: str) -> str:
    """Lo que haría el profesor en IsardVDI: crear una plantilla suya."""
    return expect(fake.post("/_test/templates", json={"owner_username": owner.email, "name": name}), 200)["id"]


def template_ids(user: User) -> set[str]:
    return {t["id"] for t in expect(user.api.get("/mockups/manage/isard-templates"), 200)}


def mockup_body(mockup: dict, **extra) -> dict:
    return {
        "translations": [
            {k: t[k] for k in ("language", "name", "short_description", "description")}
            for t in mockup["translations"]
        ],
        "is_published": True,
        **extra,
    }


# ── Cuentas del profesorado ───────────────────────────────────────────────────


def test_teacher_gets_an_isard_account_with_the_same_password(world: World) -> None:
    center_id = world.center()
    teacher = linked_teacher(world, center_id)

    account = linked(teacher)
    assert account["username"] == teacher.email
    assert account["login_url"].endswith("/login/form/remaket")
    assert isard_login(teacher.email, PASSWORD) == 200
    user = isard_user(teacher.email)
    assert (user["role"], user["group_external_gid"]) == ("advanced", f"center:{center_id}")


def test_password_change_in_remaket_reaches_isard(world: World) -> None:
    teacher = linked_teacher(world)
    new_password = "Cambiada-2026!x"
    expect(
        teacher.api.post("/users/me/password", json={"current_password": PASSWORD, "new_password": new_password}),
        204,
    )
    eventually(lambda: isard_login(teacher.email, new_password) == 200, "contraseña nueva en IsardVDI")
    assert isard_login(teacher.email, PASSWORD) == 401


def test_sync_requires_the_remaket_password(world: World) -> None:
    teacher = linked_teacher(world)
    url = "/users/me/linked-accounts/isard/sync"
    assert teacher.api.post(url, json={"password": "no-es-la-mia"}).status_code == 400
    assert teacher.api.post(url, json={"password": PASSWORD}).status_code == 202


def test_students_have_no_isard_account(world: World) -> None:
    student = world.student(world.center())
    assert expect(student.api.get("/users/me/linked-accounts"), 200) == []
    assert isard_user(student.email) is None


def test_deactivated_teacher_cannot_log_into_isard(world: World, admin) -> None:
    teacher = linked_teacher(world)
    me = expect(teacher.api.get("/users/me"), 200)
    managed = next(u for u in expect(admin.get("/users/manage"), 200) if u["id"] == me["id"])
    body = {k: managed[k] for k in ("first_name", "last_name", "email", "role", "locale", "training_center_id")}
    expect(admin.patch(f"/users/manage/{me['id']}", json={**body, "is_active": False}), 200)
    eventually(lambda: isard_login(teacher.email, PASSWORD) == 401, "cuenta desactivada en IsardVDI")


# ── Catálogo y maquetas ───────────────────────────────────────────────────────


def test_teachers_only_see_templates_of_their_center(world: World) -> None:
    author = linked_teacher(world)
    colleague = world.teacher(author.center_id)
    outsider = linked_teacher(world)
    template_id = create_template(author, "PLC de integración")

    eventually(lambda: template_id in template_ids(colleague), "catálogo sincronizado")
    assert template_id not in template_ids(outsider)
    [row] = [t for t in expect(colleague.api.get("/mockups/manage/isard-templates"), 200) if t["id"] == template_id]
    assert row["owner"] == "Test Teacher"  # nombre en ReMaKET del autor


def test_mockup_template_must_belong_to_the_center(world: World) -> None:
    author = linked_teacher(world)
    outsider = linked_teacher(world)
    template_id = create_template(author, "Plantilla ajena")
    eventually(lambda: template_id in template_ids(author), "catálogo sincronizado")

    mockup = world.mockup(outsider)
    rejected = outsider.api.patch(
        f"/mockups/manage/{mockup['id']}", json=mockup_body(mockup, isard_template_id=template_id)
    )
    assert rejected.status_code == 400, rejected.text

    forged = author.api.patch(
        f"/mockups/manage/{world.mockup(author)['id']}",
        json=mockup_body(mockup, isard_template_id=template_id, isard_template_name="Falso"),
    )
    assert forged.status_code == 422, forged.text


def test_reservation_gets_a_working_link_that_stops_working_when_cancelled(
    world: World, mailbox: Mailbox
) -> None:
    teacher = linked_teacher(world)
    template_id = create_template(teacher, "PLC para reservar")
    eventually(lambda: template_id in template_ids(teacher), "catálogo sincronizado")
    mockup = world.mockup(teacher)
    saved = expect(
        teacher.api.patch(f"/mockups/manage/{mockup['id']}", json=mockup_body(mockup, isard_template_id=template_id)),
        200,
    )
    assert saved["isard_template_name"] == "PLC para reservar"

    start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=1)
    slot = world.slot(teacher, mockup["id"], window=(start.isoformat(), (start + timedelta(minutes=40)).isoformat()))
    student = world.student(world.center())
    reservation = world.reserve(student, slot["id"])

    # La maqueta tiene su propio usuario en IsardVDI, dueño de las máquinas.
    eventually(lambda: isard_user(mockup["slug"]), "usuario de la maqueta (su slug)")

    # Confirmación de la reserva + correo con el acceso a la máquina.
    emails = mailbox.wait_for(student.email, count=2, timeout=WORKER_TIMEOUT)
    [access] = [m for m in emails if "/vw/" in m.html]
    link = extract(r'href="(http[^"]+/vw/[^"]+)"', access.html)
    assert link.startswith(FAKE_ISARD_URL)
    assert httpx.get(link, timeout=5).status_code == 200

    # El mismo enlace está en ReMaKET: en «Mis reservas» y para el profesorado de la maqueta.
    [mine] = [r for r in expect(student.api.get("/reservations/me"), 200) if r["id"] == reservation["id"]]
    assert mine["vm"] == {"status": "ready", "access_url": link, "access_from": None}
    [seen] = [r for r in expect(teacher.api.get("/reservations/teacher"), 200) if r["id"] == reservation["id"]]
    assert seen["vm"]["access_url"] == link
    # El alumno es de otro centro: su propio profesor, al ver ReMaKET como él (solo
    # lectura), ve también el enlace, como el alumno.
    own_teacher = world.teacher(student.center_id)
    viewing = expect(own_teacher.api.post(f"/auth/impersonate/{student.id}"), 200)
    [as_student] = [
        r for r in expect(Api(viewing["access_token"]).get("/reservations/me"), 200) if r["id"] == reservation["id"]
    ]
    assert as_student["vm"]["access_url"] == link

    # Al cancelar, el worker oculta la máquina (el enlace deja de valer) y la elimina.
    expect(student.api.delete(f"/reservations/{reservation['id']}"), 204)
    eventually(lambda: httpx.get(link, timeout=5).status_code == 404, "el enlace deja de funcionar")
    [after] = [r for r in expect(student.api.get("/reservations/me"), 200) if r["id"] == reservation["id"]]
    assert after["vm"] is None or after["vm"]["access_url"] is None
