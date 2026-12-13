"""Fixtures compartidas para la suite de tests.

Los tests usan PostgreSQL, la misma base de datos que producción:

- El servidor lo indica ``TEST_DATABASE_URL`` (el CI usa un servicio
  ``postgres``; en local, ``make test-backend`` levanta uno desechable en
  Docker con ``scripts/test-backend.sh``).
- La suite crea en ese servidor una base de datos propia, le aplica las
  migraciones (``alembic upgrade head``) y la elimina al acabar: nunca toca
  la base de datos de la URL.
- Cada test se ejecuta dentro de una transacción que se deshace al final. La
  sesión trabaja sobre un SAVEPOINT, así que el código puede hacer
  ``commit()`` y ``rollback()`` con normalidad.

La dependencia ``get_db`` de FastAPI se sustituye por esa sesión, y el envío
de email por un doble para no depender de un servidor SMTP.
"""

import os
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, make_url, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.auth.jwt import create_access_token
from app.config import settings, sqlalchemy_database_url
from app.dependencies import get_db
from app.main import app
from app.models import User
from app.models.enums import Language, Role
from app.services import auth_service
from app.services.auth_service import hash_password

# bcrypt con el coste mínimo: con el de producción (12 rondas) cifrar las
# contraseñas de los fixtures ocupa casi todo el tiempo de la suite. Solo
# afecta a los tests; producción mantiene su coste.
auth_service.BCRYPT_ROUNDS = 4

# Secreto JWT de 64 bytes, como los que genera scripts/init-env.sh: con el valor
# por defecto (23 bytes), PyJWT avisa en cada token (InsecureKeyLengthWarning).
settings.jwt_secret = "secreto-jwt-de-los-tests-" + "0" * 39

# ── Dobles de email ───────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _silence_email(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Captura los envíos de email en vez de conectarse por SMTP."""
    sent: list[dict] = []

    def _fake_send_email(to: str, subject: str, body_html: str) -> None:
        sent.append({"to": to, "subject": subject, "body": body_html})

    import app.services.email_service as email_service

    monkeypatch.setattr(email_service, "send_email", _fake_send_email, raising=False)
    for name in dir(email_service):
        if name.startswith("send_") and name != "send_email":
            monkeypatch.setattr(
                email_service,
                name,
                lambda *a, **k: sent.append({"call": name, "args": a, "kwargs": k}),
                raising=False,
            )
    return sent


# ── Base de datos ─────────────────────────────────────────────────────────────

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def db_engine() -> Generator[Engine, None, None]:
    """Base de datos desechable con el esquema de las migraciones."""
    server_url = os.environ.get("TEST_DATABASE_URL")
    if not server_url:
        pytest.exit(
            "Los tests necesitan PostgreSQL: usa `make test-backend` (levanta uno "
            "desechable en Docker) o define TEST_DATABASE_URL.",
            returncode=4,
        )
    server = make_url(sqlalchemy_database_url(server_url))
    name = f"remaket_test_{uuid4().hex[:12]}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(server.set(database=name))
    try:
        config = Config()
        config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Sesión dentro de una transacción que se deshace al acabar el test."""
    with db_engine.connect() as conn:
        transaction = conn.begin()
        session = Session(bind=conn, autoflush=False, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


# ── Carreras entre conexiones ─────────────────────────────────────────────────


@pytest.fixture()
def race_engine(db_engine: Engine) -> Generator[Engine, None, None]:
    """Engine sin pool para abrir varias sesiones con conexiones reales.

    Para los tests de carreras: cada sesión es una transacción propia, fuera
    de la que deshace ``db_session``, así que solo ven lo que se confirma.
    """
    engine = create_engine(db_engine.url, poolclass=NullPool)
    yield engine
    engine.dispose()


RACE_PASSWORD = "ChangeMe123!"


@pytest.fixture()
def race_teacher(race_engine: Engine) -> Generator[str, None, None]:
    """Profesor con centro confirmado de verdad (lo ven todas las conexiones).

    Devuelve su id. Al acabar se borran él, su centro, su cuenta vinculada y su
    contraseña en cola.
    """
    from app.models import LinkedAccount, PasswordOutbox, TrainingCenter

    with Session(race_engine) as db:
        center = TrainingCenter(name="Centro carrera", code=f"R{uuid4().hex[:6]}")
        db.add(center)
        db.flush()
        user = User(
            id=str(uuid4()), first_name="Profe", last_name="Carrera",
            email=f"carrera-{uuid4().hex[:8]}@remaket.local",
            password_hash=hash_password(RACE_PASSWORD), role=Role.TEACHER,
            training_center_id=center.id,
        )
        db.add(user)
        db.commit()
        user_id, center_id = user.id, center.id
    yield user_id
    with Session(race_engine) as db:
        db.execute(delete(PasswordOutbox).where(PasswordOutbox.user_id == user_id))
        db.execute(delete(LinkedAccount).where(LinkedAccount.user_id == user_id))
        db.execute(delete(User).where(User.id == user_id))
        db.execute(delete(TrainingCenter).where(TrainingCenter.id == center_id))
        db.commit()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ── Factorías de datos ────────────────────────────────────────────────────────


@pytest.fixture()
def make_center(db_session: Session):
    from app.models import TrainingCenter

    def _make(name: str = "Centro Demo", code: str = "DEMO") -> TrainingCenter:
        center = TrainingCenter(name=name, code=code)
        db_session.add(center)
        db_session.commit()
        db_session.refresh(center)
        return center

    return _make


@pytest.fixture()
def make_user(db_session: Session):
    def _make(
        *,
        email: str = "user@remaket.local",
        role: Role = Role.STUDENT,
        password: str = "ChangeMe123!",
        training_center_id: str | None = None,
        is_active: bool = True,
        must_change_password: bool = False,
        first_name: str = "Nombre",
        last_name: str = "Apellido",
        locale: Language = Language.ES,
    ) -> User:
        from uuid import uuid4

        user = User(
            id=str(uuid4()),
            first_name=first_name,
            last_name=last_name,
            email=email.lower(),
            password_hash=hash_password(password),
            role=role,
            locale=locale,
            training_center_id=training_center_id,
            is_active=is_active,
            must_change_password=must_change_password,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _make


@pytest.fixture()
def auth_headers():
    def _headers(user: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(user.id)}"}

    return _headers


@pytest.fixture()
def make_slot(db_session: Session):
    from uuid import uuid4

    from app.models import AvailabilitySlot, Mockup

    def _make(
        *,
        training_center_id: str,
        created_by_id: str,
        capacity: int = 1,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
        is_published: bool = True,
        name: str = "Maqueta Demo",
        slug: str | None = None,
    ) -> tuple[Mockup, AvailabilitySlot]:
        mockup = Mockup(
            id=str(uuid4()),
            name=name,
            slug=slug or f"maqueta-{uuid4().hex[:8]}",
            training_center_id=training_center_id,
            created_by_id=created_by_id,
            is_published=is_published,
        )
        db_session.add(mockup)
        db_session.flush()
        slot = AvailabilitySlot(
            id=str(uuid4()),
            mockup_id=mockup.id,
            starts_at=starts_at or datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=ends_at or datetime.now(timezone.utc) + timedelta(days=1, hours=1),
            capacity=capacity,
        )
        db_session.add(slot)
        db_session.commit()
        db_session.refresh(mockup)
        db_session.refresh(slot)
        return mockup, slot

    return _make


@pytest.fixture()
def published_mockup(make_slot):
    """Atajo para los tests que solo necesitan una maqueta con un slot."""
    return make_slot
