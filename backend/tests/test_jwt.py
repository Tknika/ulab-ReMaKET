"""JWT de sesión (PyJWT): qué tokens acepta `decode_access_token` y cuáles rechaza."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.auth.jwt import InvalidTokenError, create_access_token, decode_access_token
from app.config import settings

#: Token emitido con python-jose 3.5.0, la librería anterior, para comprobar que
#: las sesiones abiertas siguen valiendo tras el cambio a PyJWT. Generado con:
#:   jose.jwt.encode({"sub": "u1", "act": {"sub": "a1"}, "scope": "read",
#:                    "exp": 4102444800}, PYTHON_JOSE_SECRET, algorithm="HS256")
PYTHON_JOSE_TOKEN = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJzdWIiOiJ1MSIsImFjdCI6eyJzdWIiOiJhMSJ9LCJzY29wZSI6InJlYWQiLCJleHAiOjQxMDI0NDQ4MDB9"
    ".nuP8ik2oVLNsCrzjd03vgj5qBvFrhWYG1wfwWSjOxpU"
)
PYTHON_JOSE_SECRET = "secreto-de-prueba-de-python-jose-3.5.0"


def in_minutes(minutes: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def sign(payload: dict, secret: str | None = None, algorithm: str | None = None) -> str:
    return jwt.encode(
        payload, secret or settings.jwt_secret, algorithm=algorithm or settings.jwt_algorithm
    )


def test_token_propio_se_decodifica() -> None:
    claims = decode_access_token(create_access_token("u1", expires_in_seconds=60))
    assert (claims.subject, claims.actor, claims.read_only) == ("u1", None, False)
    assert claims.expires_at <= in_minutes(1) + timedelta(seconds=1)


def test_token_de_python_jose_sigue_valiendo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "jwt_secret", PYTHON_JOSE_SECRET)
    monkeypatch.setattr(settings, "jwt_algorithm", "HS256")
    claims = decode_access_token(PYTHON_JOSE_TOKEN)
    assert (claims.subject, claims.actor, claims.read_only) == ("u1", "a1", True)
    assert claims.expires_at == datetime(2100, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("algorithm", ["HS384", "HS512"])
def test_otros_algoritmos_hs(monkeypatch: pytest.MonkeyPatch, algorithm: str) -> None:
    monkeypatch.setattr(settings, "jwt_secret", "s" * 64)
    monkeypatch.setattr(settings, "jwt_algorithm", algorithm)
    assert decode_access_token(create_access_token("u1")).subject == "u1"


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"sub": "u1", "exp": in_minutes(-1)}, id="caducado"),
        pytest.param({"exp": in_minutes(5)}, id="sin-sub"),
        pytest.param({"sub": "", "exp": in_minutes(5)}, id="sub-vacio"),
        pytest.param({"sub": 3, "exp": in_minutes(5)}, id="sub-no-texto"),
        pytest.param({"sub": "u1"}, id="sin-exp"),
        pytest.param({"sub": "u1", "exp": "mañana"}, id="exp-no-numerico"),
        pytest.param({"sub": "u1", "exp": in_minutes(5), "scope": "write"}, id="scope"),
    ],
)
def test_claims_invalidos_se_rechazan(payload: dict) -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(sign(payload))


def test_firmado_con_otro_secreto_se_rechaza() -> None:
    token = sign({"sub": "u1", "exp": in_minutes(5)}, secret="otro-secreto-" + "x" * 32)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_otro_algoritmo_hs_se_rechaza() -> None:
    """Solo vale el algoritmo configurado, aunque la firma sea correcta."""
    other = "HS512" if settings.jwt_algorithm != "HS512" else "HS256"
    token = sign({"sub": "u1", "exp": in_minutes(5)}, secret="s" * 64, algorithm=other)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_alg_none_se_rechaza() -> None:
    token = jwt.encode({"sub": "u1", "exp": in_minutes(5)}, None, algorithm="none")
    assert token.endswith(".")  # Sin firma.
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


@pytest.mark.parametrize("token", ["", "no-es-un-jwt", "a.b.c"])
def test_token_mal_formado_se_rechaza(token: str) -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)
