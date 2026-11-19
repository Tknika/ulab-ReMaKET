"""Autenticación: login, perfil y restablecimiento de contraseña por correo."""

import pytest

from conftest import (
    DEMO_PASSWORD,
    PASSWORD,
    Api,
    Mailbox,
    World,
    expect,
    extract,
    login,
)


@pytest.mark.parametrize(
    ("email", "role"),
    [
        ("admin@remaket.local", "ADMIN"),
        ("teacher@remaket.local", "TEACHER"),
        ("student@remaket.local", "STUDENT"),
    ],
)
def test_demo_users_can_log_in(email: str, role: str) -> None:
    me = expect(login(email, DEMO_PASSWORD).get("/users/me"), 200)
    assert me["email"] == email
    assert me["role"] == role


def test_wrong_password_is_rejected(anonymous: Api) -> None:
    response = anonymous.post(
        "/auth/login",
        json={"email": "admin@remaket.local", "password": "Incorrecta-123!"},
    )
    assert response.status_code == 401


def test_protected_endpoint_requires_token(anonymous: Api) -> None:
    assert anonymous.get("/users/me").status_code == 401


def test_password_reset_through_email(
    world: World, mailbox: Mailbox, anonymous: Api
) -> None:
    student = world.student(world.center())
    new_password = "Restablecida-2026!"

    expect(anonymous.post("/auth/forgot-password", json={"email": student.email}), 204)

    [email] = mailbox.wait_for(student.email)
    token = extract(r"reset-password\?token=([A-Za-z0-9_\-]+)", email.html)

    expect(
        anonymous.post(
            "/auth/reset-password", json={"token": token, "new_password": new_password}
        ),
        204,
    )

    # La contraseña nueva funciona y la antigua ya no.
    expect(login(student.email, new_password).get("/users/me"), 200)
    old = anonymous.post(
        "/auth/login", json={"email": student.email, "password": PASSWORD}
    )
    assert old.status_code == 401

    # El enlace es de un solo uso.
    reused = anonymous.post(
        "/auth/reset-password", json={"token": token, "new_password": "OtraMas-2026!"}
    )
    assert reused.status_code >= 400


def test_forgot_password_for_unknown_email_sends_nothing(
    mailbox: Mailbox, anonymous: Api
) -> None:
    address = "nadie-existe@integracion.remaket.test"
    # Siempre 204, para no revelar qué correos existen.
    expect(anonymous.post("/auth/forgot-password", json={"email": address}), 204)
    mailbox.assert_none_to(address)
