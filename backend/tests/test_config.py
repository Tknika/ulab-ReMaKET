"""Configuración: la URL de la base de datos usa el driver psycopg 3 y el JWT, la familia HS."""

import pytest
from pydantic import ValidationError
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


@pytest.mark.parametrize("algorithm", ["HS256", "HS384", "HS512"])
def test_jwt_algorithm_admite_la_familia_hs(
    monkeypatch: pytest.MonkeyPatch, algorithm: str
) -> None:
    monkeypatch.setenv("JWT_ALGORITHM", algorithm)
    assert Settings(_env_file=None).jwt_algorithm == algorithm


@pytest.mark.parametrize("algorithm", ["RS256", "ES256", "none", "hs256", ""])
def test_jwt_algorithm_rechaza_el_resto(monkeypatch: pytest.MonkeyPatch, algorithm: str) -> None:
    """La clave es un secreto compartido: un algoritmo asimétrico o ``none`` no arranca."""
    monkeypatch.setenv("JWT_ALGORITHM", algorithm)
    with pytest.raises(ValidationError, match="jwt_algorithm"):
        Settings(_env_file=None)


def test_claves_s3_sin_valor_por_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin S3_ACCESS_KEY ni S3_SECRET_KEY quedan vacías: nunca un secreto público del repositorio."""
    monkeypatch.delenv("S3_ACCESS_KEY", raising=False)
    monkeypatch.delenv("S3_SECRET_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.s3_access_key == ""
    assert settings.s3_secret_key == ""
