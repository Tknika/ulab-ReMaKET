"""Fixtures compartidas para la suite de tests.

Los tests usan SQLite en memoria (no requieren PostgreSQL ni Docker) y
sobreescriben la dependencia `get_db` de FastAPI. El envío de email se
sustituye siempre por un doble para no depender de un servidor SMTP.
"""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.jwt import create_access_token
from app.database import Base
from app.dependencies import get_db
from app.main import app
from app.models import User
from app.models.enums import Language, Role
from app.services.auth_service import hash_password, pwd_context

# bcrypt con el coste mínimo: con el de producción (12 rondas) cifrar las
# contraseñas de los fixtures ocupa casi todo el tiempo de la suite. Solo
# afecta a los tests; producción mantiene su coste.
pwd_context.update(bcrypt__rounds=4)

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


# ── Base de datos en memoria ──────────────────────────────────────────────────


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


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
