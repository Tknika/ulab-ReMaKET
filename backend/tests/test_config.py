"""Configuración: la URL de la base de datos usa el driver psycopg 3."""

import pytest
from sqlalchemy import make_url

from app.config import Settings, sqlalchemy_database_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "postgresql://postgres:postgres@postgres:5432/remaket",
            "postgresql+psycopg://postgres:postgres@postgres:5432/remaket",
        ),
        ("postgres://u:p@db/remaket", "postgresql+psycopg://u:p@db/remaket"),
        ("postgresql+psycopg2://u:p@db/remaket", "postgresql+psycopg://u:p@db/remaket"),
        ("postgresql+psycopg://u:p@db/remaket", "postgresql+psycopg://u:p@db/remaket"),
        # Contraseña codificada: se conserva tal cual.
        ("postgresql://u:p%40ss@db/remaket", "postgresql+psycopg://u:p%40ss@db/remaket"),
        # Otros dialectos no se tocan.
        ("sqlite:///remaket.db", "sqlite:///remaket.db"),
    ],
)
def test_sqlalchemy_database_url(url: str, expected: str) -> None:
    assert sqlalchemy_database_url(url) == expected


def test_settings_normaliza_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p%40ss@db:5432/remaket")

    url = make_url(Settings(_env_file=None).database_url)

    assert url.drivername == "postgresql+psycopg"
    assert url.password == "p@ss"
    assert url.database == "remaket"


def test_settings_por_defecto_usa_psycopg3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert make_url(Settings(_env_file=None).database_url).drivername == "postgresql+psycopg"
