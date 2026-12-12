"""Comprobación de las contraseñas demo antes de cargar los datos (seed.py)."""

import pytest

import seed
from app.config import settings


def test_contrasenas_demo_por_defecto_cumplen_la_politica() -> None:
    seed.check_demo_passwords()


def test_contrasenas_de_staging_cumplen_la_politica(monkeypatch: pytest.MonkeyPatch) -> None:
    # El formato que genera el playbook en staging: `Rk1-` + 24 hexadecimales,
    # aquí solo ceros (el peor caso: el azar no aporta ninguna clase).
    for who in ("admin", "teacher", "student"):
        monkeypatch.setattr(settings, f"default_{who}_password", "Rk1-" + "0" * 24)
    seed.check_demo_passwords()


def test_contrasena_demo_invalida_detiene_el_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "default_teacher_password", "0" * 24)  # hex sin prefijo
    monkeypatch.setattr(settings, "default_student_password", "corta1!")

    with pytest.raises(SystemExit) as exc:
        seed.check_demo_passwords()

    message = str(exc.value.code)
    assert "DEFAULT_TEACHER_PASSWORD" in message
    assert "DEFAULT_STUDENT_PASSWORD" in message
    assert "DEFAULT_ADMIN_PASSWORD" not in message
