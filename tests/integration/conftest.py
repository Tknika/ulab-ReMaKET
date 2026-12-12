"""Fixtures de los tests de integración.

Son tests de caja negra: hablan HTTP con la aplicación a través de nginx, como
lo haría un navegador, y con la API de Mailpit para leer los correos. No
importan código del backend.

Requieren el stack de desarrollo levantado (`make up`) y se ejecutan con
`make test-integration`.

Aislamiento: cada test crea sus propios datos a través de la API (centros,
profesores, alumnos, maquetas) con identificadores únicos, partiendo solo del
admin que carga el seed. Los correos se buscan por destinatario, que también
es único, así que los tests no dependen del orden ni se pisan entre sí.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
import pytest

BASE_URL = os.environ.get(
    "INTEGRATION_BASE_URL",
    f"http://127.0.0.1:{os.environ.get('WEB_BIND_PORT', '3003')}",
)
FAKE_ISARD_URL = os.environ.get(
    "INTEGRATION_FAKE_ISARD_URL",
    f"http://127.0.0.1:{os.environ.get('FAKE_ISARD_PORT', '8099')}",
)
MAILPIT_URL = os.environ.get(
    "INTEGRATION_MAILPIT_URL",
    f"http://127.0.0.1:{os.environ.get('MAILPIT_UI_PORT', '8025')}",
)
ADMIN_EMAIL = "admin@remaket.local"
DEMO_PASSWORD = "ChangeMe123!"
#: Contraseña de los usuarios que crean los tests (cumple la política).
PASSWORD = "Integracion-2026!"

#: PNG de 1x1 píxel válido.
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


# ── Clientes HTTP ─────────────────────────────────────────────────────────────


class Api:
    """Cliente de la API (a través de nginx, bajo /api) con un token opcional."""

    def __init__(self, token: str | None = None) -> None:
        self.token = token
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = httpx.Client(
            base_url=f"{BASE_URL}/api", headers=headers, timeout=30
        )

    def get(self, path: str, **kw) -> httpx.Response:
        return self._client.get(path, **kw)

    def post(self, path: str, **kw) -> httpx.Response:
        return self._client.post(path, **kw)

    def patch(self, path: str, **kw) -> httpx.Response:
        return self._client.patch(path, **kw)

    def put(self, path: str, **kw) -> httpx.Response:
        return self._client.put(path, **kw)

    def delete(self, path: str, **kw) -> httpx.Response:
        return self._client.delete(path, **kw)


def expect(response: httpx.Response, status: int) -> dict | list | None:
    """Comprueba el código de estado y devuelve el JSON (o None si no hay cuerpo)."""
    assert response.status_code == status, (
        f"{response.request.method} {response.request.url} → {response.status_code} "
        f"(esperado {status}): {response.text[:500]}"
    )
    return response.json() if response.content else None


def login(email: str, password: str = PASSWORD) -> Api:
    data = expect(
        Api().post("/auth/login", json={"email": email, "password": password}), 200
    )
    return Api(data["access_token"])


# ── Mailpit ───────────────────────────────────────────────────────────────────


@dataclass
class Email:
    id: str
    subject: str
    to: list[str]
    html: str
    text: str


class Mailbox:
    """Lectura de los correos capturados por Mailpit."""

    def __init__(self) -> None:
        self._client = httpx.Client(base_url=f"{MAILPIT_URL}/api/v1", timeout=10)

    def messages_to(self, address: str) -> list[Email]:
        summaries = self._client.get(
            "/search", params={"query": f'to:"{address}"'}
        ).json()
        return [self._load(m["ID"]) for m in summaries.get("messages", [])]

    def wait_for(
        self, address: str, count: int = 1, timeout: float = 10
    ) -> list[Email]:
        """Espera a que `address` tenga al menos `count` correos y los devuelve."""
        deadline = time.monotonic() + timeout
        while True:
            messages = self.messages_to(address)
            if len(messages) >= count or time.monotonic() > deadline:
                assert len(messages) >= count, (
                    f"Se esperaban {count} correo(s) para {address} y hay {len(messages)}: "
                    f"{[m.subject for m in messages]}"
                )
                return messages
            time.sleep(0.3)

    def assert_none_to(self, address: str, wait: float = 1.5) -> None:
        """Comprueba que `address` no ha recibido correos (tras un margen)."""
        time.sleep(wait)
        messages = self.messages_to(address)
        assert (
            not messages
        ), f"{address} no debería tener correos: {[m.subject for m in messages]}"

    def _load(self, message_id: str) -> Email:
        m = self._client.get(f"/message/{message_id}").json()
        return Email(
            id=message_id,
            subject=m.get("Subject", ""),
            to=[t["Address"].lower() for t in m.get("To") or []],
            html=m.get("HTML", ""),
            text=m.get("Text", ""),
        )


# ── Datos de prueba ───────────────────────────────────────────────────────────


def unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def future_window(days: int = 3, hour: int = 10, minutes: int = 60) -> tuple[str, str]:
    """Franja futura (ISO 8601 con zona) de la duración indicada."""
    start = (datetime.now(timezone.utc) + timedelta(days=days)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    return start.isoformat(), (start + timedelta(minutes=minutes)).isoformat()


@dataclass
class User:
    id: str
    email: str
    center_id: str
    api: Api


@dataclass
class World:
    """Factoría de datos aislados para un test. Usa el admin del seed."""

    admin: Api

    def center(self, name: str | None = None) -> str:
        code = unique("IT").upper()
        data = expect(
            self.admin.post(
                "/training-centers",
                json={"name": name or f"Centro {code}", "code": code},
            ),
            201,
        )
        return data["id"]

    def user(self, role: str, center_id: str, locale: str = "ES") -> User:
        email = f"{unique(role.lower())}@integracion.remaket.test"
        data = expect(
            self.admin.post(
                "/users/manage",
                json={
                    "first_name": "Test",
                    "last_name": role.title(),
                    "email": email,
                    "password": PASSWORD,
                    "role": role,
                    "locale": locale,
                    "training_center_id": center_id,
                },
            ),
            201,
        )
        return User(id=data["id"], email=email, center_id=center_id, api=login(email))

    def teacher(self, center_id: str) -> User:
        return self.user("TEACHER", center_id)

    def student(self, center_id: str, locale: str = "ES") -> User:
        return self.user("STUDENT", center_id, locale)

    def mockup(
        self, teacher: User, *, published: bool = True, images: list[dict] | None = None
    ) -> dict:
        name = unique("Maqueta")
        translations = [
            {
                "language": lang,
                "name": f"{name} {lang}",
                "short_description": f"Corta {lang}",
                "description": f"Descripción {lang}",
            }
            for lang in ("EU", "ES", "EN")
        ]
        return expect(
            teacher.api.post(
                "/mockups/manage",
                json={
                    "translations": translations,
                    "is_published": published,
                    "images": images or [],
                },
            ),
            201,
        )

    def slot(
        self,
        teacher: User,
        mockup_id: str,
        *,
        capacity: int = 1,
        days: int = 3,
        allowed_center_ids: list[str] | None = None,
        window: tuple[str, str] | None = None,
    ) -> dict:
        starts_at, ends_at = window or future_window(days=days)
        return expect(
            teacher.api.post(
                f"/mockups/manage/{mockup_id}/slots",
                json={
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "capacity": capacity,
                    "allowed_center_ids": allowed_center_ids or [],
                },
            ),
            201,
        )

    def reserve(self, student: User, slot_id: str) -> dict:
        return expect(student.api.post("/reservations", json={"slot_id": slot_id}), 201)


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(scope="session", autouse=True)
def _stack_is_up() -> None:
    """Falla pronto y con un mensaje claro si el stack no está levantado."""
    try:
        health = httpx.get(f"{BASE_URL}/api/health", timeout=5)
        httpx.get(f"{MAILPIT_URL}/api/v1/messages", timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.exit(
            f"El stack no responde ({exc}). Levántalo con `make up`.", returncode=2
        )
    if health.json().get("status") != "ok":
        pytest.exit(f"/api/health respondió {health.text}", returncode=2)


@pytest.fixture(scope="session")
def admin() -> Api:
    return login(ADMIN_EMAIL, DEMO_PASSWORD)


@pytest.fixture()
def world(admin: Api) -> Iterator[World]:
    yield World(admin=admin)


@pytest.fixture(scope="session")
def mailbox() -> Mailbox:
    return Mailbox()


@pytest.fixture()
def anonymous() -> Api:
    return Api()


def extract(pattern: str, text: str) -> str:
    match = re.search(pattern, text)
    assert match, f"No se encontró {pattern!r} en el correo"
    return match.group(1)
