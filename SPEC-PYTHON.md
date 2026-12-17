# Remaket – Especificación Completa del Proyecto (Stack Python)

> Documento de referencia para modelos de IA. Contiene la arquitectura, stack, modelos de datos, API, frontend, convenciones de código y estado funcional del proyecto.  
> Esta versión utiliza **FastAPI + SQLAlchemy + Vue.js SPA** en lugar de NestJS + Prisma + Next.js.

---

## 1. Descripción del Proyecto

**Remaket** es una plataforma web de gestión de reservas para maquetas industriales en centros formativos. Permite que estudiantes reserven tiempo en maquetas físicas o virtuales, que profesores gestionen disponibilidad y reservas, y que administradores controlen centros, usuarios y estadísticas.

Soporta tres idiomas de forma obligatoria: **euskera (eu)**, **castellano (es)** e **inglés (en)**. Toda cadena visible al usuario pasa por el sistema de traducciones (vue-i18n en el frontend).

---

## 2. Stack Tecnológico

| Capa | Tecnología | Versión mínima |
|---|---|---|
| Frontend | Vue.js | 3.x |
| Estilos | Tailwind CSS | 4.x |
| HTTP client | Axios | 1.x |
| Enrutamiento SPA | Vue Router | 4.x |
| i18n | vue-i18n | 9.x |
| Build tool | Vite | 6.x |
| Lenguaje frontend | TypeScript | 5.x |
| Backend | FastAPI | 0.115+ |
| Validación/schemas | Pydantic | v2 |
| Lenguaje backend | Python | 3.11+ |
| ORM | SQLAlchemy | 2.x (declarative) |
| Driver de PostgreSQL | psycopg | 3.x |
| Migraciones | Alembic | 1.x |
| Base de datos | PostgreSQL | 15+ |
| Cola de tareas | Celery | 5.x |
| Broker de cola | Redis | 7 |
| Autenticación | PyJWT + bcrypt | — |
| Servidor ASGI | Uvicorn | — |
| Almacenamiento archivos | Garage (S3) | 2.x |
| Email dev | MailHog | 1.x |
| Transporte SMTP | smtplib / aiosmtplib | — |
| TLS | HTTPS / TLS 1.3 | — |

---

## 3. Estructura del Proyecto

```
remaket/
├── backend/                      → API FastAPI
│   ├── app/
│   │   ├── main.py               → Creación de la app, CORS, routers
│   │   ├── config.py             → Settings con Pydantic BaseSettings
│   │   ├── database.py           → Engine SQLAlchemy, SessionLocal, Base
│   │   ├── dependencies.py       → Inyección de dependencias (DB, usuario actual)
│   │   ├── models/               → Modelos SQLAlchemy (tablas)
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── training_center.py
│   │   │   ├── mockup.py
│   │   │   ├── availability_slot.py
│   │   │   └── reservation.py
│   │   ├── schemas/              → Pydantic schemas (request/response)
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── user.py
│   │   │   ├── training_center.py
│   │   │   ├── mockup.py
│   │   │   ├── availability_slot.py
│   │   │   └── reservation.py
│   │   ├── routers/              → Endpoints FastAPI
│   │   │   ├── auth.py
│   │   │   ├── users.py
│   │   │   ├── training_centers.py
│   │   │   ├── mockups.py
│   │   │   └── reservations.py
│   │   ├── services/             → Lógica de negocio
│   │   │   ├── auth_service.py
│   │   │   ├── user_service.py
│   │   │   ├── mockup_service.py
│   │   │   └── reservation_service.py
│   │   ├── auth/
│   │   │   ├── jwt.py            → Crear/verificar tokens JWT
│   │   │   └── guards.py         → Dependencias de autenticación y roles
│   │   └── worker/
│   │       ├── celery_app.py     → Instancia Celery + configuración Redis
│   │       └── tasks.py          → Tareas de email (reservation-emails)
│   ├── alembic/                  → Migraciones
│   │   ├── env.py
│   │   └── versions/
│   ├── alembic.ini
│   ├── seed.py                   → Datos iniciales demo
│   ├── requirements.txt          → Dependencias Python
│   └── Dockerfile
├── frontend/                     → SPA Vue.js + Vite
│   ├── src/
│   │   ├── main.ts               → Punto de entrada, createApp, router, i18n
│   │   ├── App.vue               → RouterView raíz y layout global
│   │   ├── router/
│   │   │   └── index.ts          → Vue Router v4, rutas y navigation guards
│   │   ├── layouts/
│   │   │   └── MainLayout.vue    → Layout con SiteHeader + RouterView
│   │   ├── pages/                → Vistas (una por ruta, SFCs)
│   │   │   ├── HomePage.vue
│   │   │   ├── LoginPage.vue
│   │   │   ├── DashboardPage.vue
│   │   │   ├── ProfilePage.vue
│   │   │   ├── MockupsPage.vue       → Catálogo; para el profesorado, primero las de su centro
│   │   │   ├── MockupDetailPage.vue
│   │   │   ├── ReservationsPage.vue
│   │   │   ├── StudentsPage.vue
│   │   │   └── admin/
│   │   │       ├── AdminPage.vue
│   │   │       ├── CentersPage.vue
│   │   │       ├── UsersPage.vue
│   │   │       ├── MockupsPage.vue
│   │   │       └── StatisticsPage.vue
│   │   ├── components/           → Componentes reutilizables (SFCs)
│   │   ├── composables/          → Composables Vue (useAuth, useLocale, useApi)
│   │   ├── api/                  → Clientes Axios por dominio
│   │   │   ├── axios.ts          → Instancia base con interceptores
│   │   │   ├── auth.ts
│   │   │   ├── users.ts
│   │   │   ├── mockups.ts
│   │   │   ├── reservations.ts
│   │   │   └── trainingCenters.ts
│   │   ├── i18n/
│   │   │   ├── index.ts          → Configuración vue-i18n (createI18n)
│   │   │   └── locales/
│   │   │       ├── eu.json
│   │   │       ├── es.json
│   │   │       └── en.json
│   │   ├── types/                → Tipos TypeScript compartidos (espejo de schemas Pydantic)
│   │   │   └── index.ts
│   │   ├── styles/
│   │   │   └── globals.css       → Tailwind + clases semánticas con @apply
│   │   └── utils/
│   │       └── auth.ts           → Lectura/escritura del token JWT
│   ├── index.html
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── postcss.config.js
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

### Orden de arranque / build
```
postgres → redis → backend (API + worker Celery) → frontend
```

---

## 4. Infraestructura (Docker Compose)

| Servicio | Imagen | Puerto local | Descripción |
|---|---|---|---|
| `postgres` | postgres:15-alpine | 5432 | Base de datos principal |
| `redis` | redis:7-alpine | 6379 | Broker Celery + cache |
| `garage` | dxflrs/garage | — (interno: 3900 S3 / 3903 admin) | Object storage S3 (single-node) |
| `mailhog` | mailhog/mailhog | 1025 (SMTP) / 8025 (web) | Servidor de email de desarrollo |
| `api` | build local (Python) | 4004 | FastAPI con Uvicorn |
| `worker` | build local (Python) | — | Celery worker (emails) |
| `web` | build local (Node→Nginx) | 3003 | SPA Vue.js servida por nginx |

**URLs de desarrollo:**
- Frontend: http://localhost:3003
- API (FastAPI + docs): http://localhost:4004 / http://localhost:4004/docs
- MailHog: http://localhost:8025

**`docker-compose.yml` (esquema):**
```yaml
services:
  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: remaket
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports: ["5432:5432"]
    volumes: [postgres-data:/var/lib/postgresql/data]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  garage:
    image: dxflrs/garage:v2.4.1
    environment:
      GARAGE_RPC_SECRET: ${GARAGE_RPC_SECRET}
    volumes:
      - ./scripts/garage.toml:/etc/garage.toml:ro
      - garage-meta:/var/lib/garage/meta
      - garage-data:/var/lib/garage/data
    # layout, clave S3 y bucket se crean una vez con scripts/deploy.sh

  mailhog:
    image: mailhog/mailhog:v1.0.1
    ports: ["1025:1025", "8025:8025"]

  api:
    build: { context: ./backend }
    env_file: .env
    environment:
      DATABASE_URL: postgresql://postgres:postgres@postgres:5432/remaket
      REDIS_URL: redis://redis:6379/0
    depends_on: [postgres, redis, mailhog, garage]
    ports: ["4004:4004"]
    command: uvicorn app.main:app --host 0.0.0.0 --port 4004

  worker:
    build: { context: ./backend }
    env_file: .env
    environment:
      REDIS_URL: redis://redis:6379/0
    depends_on: [redis, mailhog]
    command: celery -A app.worker.celery_app worker --loglevel=info -Q reservation-emails

  web:
    build: { context: ./frontend }
    ports: ["3003:80"]
    depends_on: [api]

volumes:
  postgres-data:
  garage-meta:
  garage-data:
```

---

## 5. Variables de Entorno

Archivo `.env` en la raíz del proyecto (`.env.example` como plantilla):

```env
# Base de datos
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/remaket

# JWT
JWT_SECRET=change-me
JWT_ALGORITHM=HS256
JWT_EXPIRES_IN_SECONDS=86400

# API
API_PORT=4004
WEB_URL=http://localhost:3003
VITE_API_URL=http://localhost:4004       # Visible en el browser (Vite)

# SMTP
SMTP_HOST=mailhog
SMTP_PORT=1025
SMTP_USER=
SMTP_PASS=
SMTP_FROM=no-reply@remaket.local

# Redis / Celery
REDIS_URL=redis://redis:6379/0

# Almacenamiento S3 (Garage)
S3_ENDPOINT=garage
S3_PORT=3900
S3_ACCESS_KEY=GK<24 hex>
S3_SECRET_KEY=<64 hex>
S3_BUCKET=remaket
S3_REGION=garage
GARAGE_RPC_SECRET=<64 hex>

# Seed demo
DEFAULT_ADMIN_EMAIL=admin@remaket.local
DEFAULT_ADMIN_PASSWORD=ChangeMe123!
DEFAULT_TEACHER_EMAIL=teacher@remaket.local
DEFAULT_TEACHER_PASSWORD=ChangeMe123!
DEFAULT_STUDENT_EMAIL=student@remaket.local
DEFAULT_STUDENT_PASSWORD=ChangeMe123!
```

**Carga en FastAPI** con `pydantic-settings`:
```python
# backend/app/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str
    jwt_secret: str
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_expires_in_seconds: int = 86400
    redis_url: str = "redis://localhost:6379/0"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_from: str = "no-reply@remaket.local"
    # ...

    class Config:
        env_file = ".env"

settings = Settings()
```

---

## 6. Esquema de Base de Datos (SQLAlchemy)

### Enums Python

```python
# backend/app/models/enums.py
import enum

class Role(str, enum.Enum):
    ADMIN   = "ADMIN"
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"

class Language(str, enum.Enum):
    EU = "EU"
    ES = "ES"
    EN = "EN"

class MaterialType(str, enum.Enum):
    PDF   = "PDF"
    URL   = "URL"
    VIDEO = "VIDEO"

class ResourceKind(str, enum.Enum):
    MATERIAL          = "MATERIAL"
    PRACTICE          = "PRACTICE"
    EXAMPLE           = "EXAMPLE"
    TEACHING_RESOURCE = "TEACHING_RESOURCE"

class ReservationStatus(str, enum.Enum):
    PENDING   = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
```

### Modelos SQLAlchemy

#### `TrainingCenter` — Centro formativo
```python
class TrainingCenter(Base):
    __tablename__ = "training_centers"

    id          = Column(String, primary_key=True, default=lambda: str(uuid4()))
    name        = Column(String, nullable=False)
    code        = Column(String, unique=True, nullable=False)
    description = Column(String, nullable=True)
    logo_url    = Column(String, nullable=True)
    website_url = Column(String, nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    updated_at  = Column(DateTime(timezone=True), onupdate=func.now())

    users   = relationship("User", back_populates="training_center")
    mockups = relationship("Mockup", back_populates="training_center")
```

#### `User` — Usuario del sistema
```python
class User(Base):
    __tablename__ = "users"

    id                  = Column(String, primary_key=True, default=lambda: str(uuid4()))
    first_name          = Column(String, nullable=False)
    last_name           = Column(String, nullable=False)
    email               = Column(String, unique=True, nullable=False, index=True)
    password_hash       = Column(String, nullable=False)
    role                = Column(Enum(Role), nullable=False)
    locale              = Column(Enum(Language), default=Language.ES)
    is_active           = Column(Boolean, default=True)
    training_center_id  = Column(String, ForeignKey("training_centers.id"), nullable=True)
    created_at          = Column(DateTime(timezone=True), server_default=func.now())
    updated_at          = Column(DateTime(timezone=True), onupdate=func.now())

    training_center = relationship("TrainingCenter", back_populates="users")
    created_mockups = relationship("Mockup", back_populates="created_by")
    reservations    = relationship("Reservation", back_populates="student")
```

#### `Mockup` — Maqueta industrial
```python
class Mockup(Base):
    __tablename__ = "mockups"

    id                  = Column(String, primary_key=True, default=lambda: str(uuid4()))
    name                = Column(String, nullable=False)
    slug                = Column(String, unique=True, nullable=False, index=True)
    short_description   = Column(String, nullable=False)
    description         = Column(Text, nullable=False)
    virtual_machine_url = Column(String, nullable=False)   # Solo en emails al reservante
    vm_username         = Column(String, nullable=True)
    vm_password         = Column(String, nullable=True)
    is_published        = Column(Boolean, default=False)
    training_center_id  = Column(String, ForeignKey("training_centers.id"), nullable=False)
    created_by_id       = Column(String, ForeignKey("users.id"), nullable=False)
    created_at          = Column(DateTime(timezone=True), server_default=func.now())
    updated_at          = Column(DateTime(timezone=True), onupdate=func.now())

    training_center    = relationship("TrainingCenter", back_populates="mockups")
    created_by         = relationship("User", back_populates="created_mockups")
    images             = relationship("MockupImage", back_populates="mockup", cascade="all, delete-orphan")
    resources          = relationship("MockupResource", back_populates="mockup", cascade="all, delete-orphan")
    availability_slots = relationship("AvailabilitySlot", back_populates="mockup", cascade="all, delete-orphan")
    reservations       = relationship("Reservation", back_populates="mockup")

    # Vistas por tipo sobre `resources`, discriminadas por `kind`. Mantienen el
    # contrato del API (materials/practices/examples/teaching_resources) sin
    # duplicar tablas.
    @property
    def materials(self): ...
    @property
    def practices(self): ...
    @property
    def examples(self): ...
    @property
    def teaching_resources(self): ...
```

#### `MockupImage`
```python
class MockupImage(Base):
    __tablename__ = "mockup_images"

    id       = Column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id = Column(String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False)
    url      = Column(String, nullable=False)
    alt_text = Column(String, nullable=True)
    position = Column(Integer, default=0)
```

#### `MockupResource` y `MockupResourceTranslation` — Recursos de la maqueta

Desde la migración `009`, los cuatro tipos de recurso (materiales, prácticas,
ejemplos y recursos docentes) viven en una **única tabla polimórfica**
discriminada por `kind`. Añadir una nueva categoría solo requiere un valor más
en el enum `ResourceKind`, sin nuevas tablas ni migraciones.

```python
class MockupResource(Base):
    __tablename__ = "mockup_resources"

    id         = Column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id  = Column(String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False, index=True)
    kind       = Column(Enum(ResourceKind), nullable=False)   # MATERIAL | PRACTICE | EXAMPLE | TEACHING_RESOURCE
    position   = Column(Integer, default=0, nullable=False)   # CHECK position >= 0
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_mockup_resources_mockup_kind", "mockup_id", "kind", "position"),
    )

class MockupResourceTranslation(Base):
    __tablename__ = "mockup_resource_translations"

    id            = Column(String, primary_key=True, default=lambda: str(uuid4()))
    resource_id   = Column(String, ForeignKey("mockup_resources.id", ondelete="CASCADE"), nullable=False)
    language      = Column(Enum(Language), nullable=False)
    title         = Column(String, nullable=False)
    description   = Column(Text, nullable=True)
    # Materiales: `resource_type` (PDF/URL/VIDEO) + `url`.
    # Prácticas/ejemplos/recursos docentes: `pdf_url`.
    resource_type = Column(Enum(MaterialType), nullable=True)
    url           = Column(String, nullable=True)
    pdf_url       = Column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint("resource_id", "language", name="uq_resource_language"),
        # Impide rellenar a la vez `url` y `pdf_url`.
        CheckConstraint("NOT (url IS NOT NULL AND pdf_url IS NOT NULL)",
                        name="ck_mockup_resource_translations_single_location"),
    )
```

> El contrato del API no cambia: las respuestas siguen exponiendo los cuatro
> buckets separados (`materials`, `practices`, `examples`,
> `teaching_resources`), construidos con los schemas Pydantic existentes.

#### `AvailabilitySlot` — Hueco de disponibilidad
```python
class AvailabilitySlot(Base):
    __tablename__ = "availability_slots"

    id                  = Column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id           = Column(String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False)
    starts_at           = Column(DateTime(timezone=True), nullable=False)
    ends_at             = Column(DateTime(timezone=True), nullable=False)
    capacity            = Column(Integer, default=1)
    recurrence_group    = Column(String, nullable=True)   # UUID para lotes batch
    is_cancelled        = Column(Boolean, default=False)
    cancellation_reason = Column(String, nullable=True)
    created_at          = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_slots_mockup_dates", "mockup_id", "starts_at", "ends_at"),
    )
```

#### `Reservation` — Reserva de un alumno
```python
class Reservation(Base):
    __tablename__ = "reservations"

    id                  = Column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id           = Column(String, ForeignKey("mockups.id"), nullable=False)
    slot_id             = Column(String, ForeignKey("availability_slots.id"), nullable=False)
    student_id          = Column(String, ForeignKey("users.id"), nullable=False)
    status              = Column(Enum(ReservationStatus), default=ReservationStatus.CONFIRMED)
    cancellation_reason = Column(String, nullable=True)
    created_at          = Column(DateTime(timezone=True), server_default=func.now())
    updated_at          = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        # Un alumno no puede tener dos reservas vivas en el mismo hueco; las anuladas no cuentan
        Index("uq_slot_student_active", "slot_id", "student_id", unique=True,
              postgresql_where=text("status <> 'CANCELLED'")),
    )
```

---

## 7. Schemas Pydantic (Request / Response)

Los schemas Pydantic son la única fuente de verdad para los contratos de la API. Los tipos TypeScript del frontend (`frontend/src/types/api.generated.ts`) se generan a partir de ellos con `make contract`, y `frontend/src/types/index.ts` los expone como alias.

### Schemas de autenticación (`schemas/auth.py`)

```python
class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class AuthUserResponse(BaseModel):
    id: str
    first_name: str
    last_name: str
    email: str
    role: Role
    locale: Language
    training_center_id: str | None
    training_center_name: str | None

    model_config = ConfigDict(from_attributes=True)

class AuthResponse(BaseModel):
    access_token: str
    user: AuthUserResponse
```

### Schemas de usuario (`schemas/user.py`)

```python
class UpdateProfileRequest(BaseModel):
    first_name: str
    last_name: str
    locale: Language

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

class CreateManagedUserRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    locale: Language
    training_center_id: str | None = None

class ManagedUserAdminRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    role: Role
    locale: Language
    training_center_id: str | None = None
    is_active: bool = True

class UpdateManagedUserRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    role: Role
    locale: Language
    training_center_id: str | None = None
    is_active: bool

class ManagedUserResponse(BaseModel):
    id: str
    first_name: str
    last_name: str
    email: str
    role: Role
    locale: Language
    is_active: bool
    training_center_id: str | None
    training_center_name: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class ImportStudentsCsvRequest(BaseModel):
    csv_content: str
    default_locale: Language = Language.ES

class ImportStudentsCsvResult(BaseModel):
    created_count: int
    skipped_count: int
    created_users: list[ManagedUserResponse]
    skipped_emails: list[str]
```

### Schemas de centro formativo (`schemas/training_center.py`)

```python
class PublicTrainingCenterResponse(BaseModel):
    id: str
    name: str
    code: str
    logo_url: str | None
    website_url: str | None

class ManagedTrainingCenterResponse(BaseModel):
    id: str
    name: str
    code: str
    description: str | None
    logo_url: str | None
    website_url: str | None
    created_at: datetime

class CreateTrainingCenterRequest(BaseModel):
    name: str
    code: str
    description: str | None = None
    logo_url: str | None = None
    website_url: str | None = None

class UpdateTrainingCenterRequest(BaseModel):
    name: str
    code: str
    description: str | None = None
    logo_url: str | None = None
    website_url: str | None = None
```

### Schemas de maqueta (`schemas/mockup.py`)

```python
class PublicMockupListItem(BaseModel):
    id: str; slug: str; name: str
    short_description: str
    training_center_name: str
    image_url: str | None

class PublicMockupDetail(BaseModel):
    id: str; slug: str; name: str
    short_description: str; description: str
    training_center_name: str
    images: list[MockupImageResponse]
    materials: list[PublicMaterialResponse]
    practices: list[DocumentItemResponse]
    examples: list[DocumentItemResponse]
    availability_slots: list[PublicAvailabilitySlotResponse]

class ManagedMockupDetail(BaseModel):
    # igual que PublicMockupDetail más:
    virtual_machine_url: str
    vm_username: str | None; vm_password: str | None
    is_published: bool
    training_center_id: str
    availability_slots: list[ManagedAvailabilitySlotResponse]

class ManagedMockupInput(BaseModel):
    name: str; short_description: str; description: str
    virtual_machine_url: str
    vm_username: str | None = None; vm_password: str | None = None
    is_published: bool
    images: list[MockupImageInput]
    materials: list[MaterialInput]
    practices: list[DocumentInput]
    examples: list[DocumentInput]
```

### Schemas de huecos de disponibilidad (`schemas/availability_slot.py`)

```python
class CreateAvailabilitySlotRequest(BaseModel):
    starts_at: datetime
    ends_at: datetime
    capacity: int = 1
    recurrence_group: str | None = None

class BatchAvailabilityRangeInput(BaseModel):
    start_time: time   # e.g. "09:00"
    end_time: time

class BatchAvailabilityRequest(BaseModel):
    start_date: date
    end_date: date
    weekdays: list[int]         # 0=lunes ... 6=domingo
    ranges: list[BatchAvailabilityRangeInput]
    capacity: int = 1
    recurrence_group: str | None = None

class CancelSlotRequest(BaseModel):
    reason: str

class BulkCancelSlotsRequest(BaseModel):
    slot_ids: list[str]
    reason: str
```

### Schemas de reservas (`schemas/reservation.py`)

```python
class CreateReservationRequest(BaseModel):
    slot_id: str

class ReservationListItem(BaseModel):
    id: str; status: ReservationStatus
    cancellation_reason: str | None; created_at: datetime
    mockup: ReservationMockupInfo
    slot: ReservationSlotInfo

class TeacherReservationListItem(ReservationListItem):
    student: ReservationStudentInfo

class CancelReservationByTeacherRequest(BaseModel):
    reason: str

class BulkCancelReservationsRequest(BaseModel):
    reservation_ids: list[str]
    reason: str
```

---

## 8. API REST (FastAPI)

**Base URL:** `http://localhost:4004`  
**OpenAPI Docs:** `http://localhost:4004/docs` (Swagger UI automático)

**Autenticación:** JWT Bearer token en header `Authorization: Bearer <token>`.

**Dependencias de FastAPI:**
```python
# backend/app/dependencies.py

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    # Verifica JWT, extrae sub, carga usuario de BD
    ...

def require_role(*roles: Role):
    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Permisos insuficientes")
        return current_user
    return dependency
```

**Configuración de la app:**
```python
# backend/app/main.py
app = FastAPI(title="Remaket API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_url],   # Restringido, no "*"
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router,             prefix="/auth",             tags=["auth"])
app.include_router(users_router,            prefix="/users",            tags=["users"])
app.include_router(training_centers_router, prefix="/training-centers", tags=["training-centers"])
app.include_router(mockups_router,          prefix="/mockups",          tags=["mockups"])
app.include_router(reservations_router,     prefix="/reservations",     tags=["reservations"])
```

### Router `auth` → `/auth`

```python
@router.post("/login", response_model=AuthResponse)
def login(dto: LoginRequest, db: Session = Depends(get_db)):
    ...
```

| Método | Endpoint | Auth | Descripción |
|---|---|---|---|
| POST | `/auth/login` | Pública | Login email+password. Devuelve `{ access_token, user }` |

### Router `users` → `/users`

```python
@router.get("/me", response_model=AuthUserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    ...

@router.patch("/me", response_model=AuthUserResponse)
def update_profile(dto: UpdateProfileRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ...
```

| Método | Endpoint | Roles | Descripción |
|---|---|---|---|
| GET | `/users/me` | Autenticado | Perfil del usuario actual |
| PATCH | `/users/me` | Autenticado | Actualizar first_name, last_name, locale |
| POST | `/users/me/password` | Autenticado | Cambiar contraseña (requiere contraseña actual) |
| GET | `/users/admins` | ADMIN | Listar administradores |
| POST | `/users/admins` | ADMIN | Crear administrador |
| GET | `/users/teachers` | ADMIN | Listar profesores |
| POST | `/users/teachers` | ADMIN | Crear profesor |
| GET | `/users/manage` | ADMIN | Listar todos los usuarios gestionables |
| POST | `/users/manage` | ADMIN | Crear usuario con rol |
| PATCH | `/users/manage/{user_id}` | ADMIN | Editar usuario |
| PATCH | `/users/manage/{user_id}/password` | ADMIN | Cambiar contraseña de usuario |
| DELETE | `/users/manage/{user_id}` | ADMIN | Eliminar usuario |
| GET | `/users/students` | TEACHER | Listar alumnos del centro del profesor |
| POST | `/users/students` | TEACHER | Crear alumno |
| PATCH | `/users/students/{user_id}` | TEACHER | Editar alumno |
| PATCH | `/users/students/{user_id}/password` | TEACHER | Cambiar contraseña de alumno |
| DELETE | `/users/students/{user_id}` | TEACHER | Eliminar alumno |
| POST | `/users/students/import-csv` | TEACHER | Importar alumnos desde CSV |

### Router `training-centers` → `/training-centers`

| Método | Endpoint | Roles | Descripción |
|---|---|---|---|
| GET | `/training-centers/public` | Pública | Centros publicados (sin datos sensibles) |
| GET | `/training-centers` | ADMIN | Listar todos los centros |
| POST | `/training-centers` | ADMIN | Crear centro |
| PATCH | `/training-centers/{center_id}` | ADMIN | Actualizar centro |
| DELETE | `/training-centers/{center_id}` | ADMIN | Eliminar centro |

### Router `mockups` → `/mockups`

| Método | Endpoint | Roles | Descripción |
|---|---|---|---|
| GET | `/mockups/public` | Pública | Maquetas publicadas (sin VM credentials) |
| GET | `/mockups/public/{slug}` | Pública | Ficha pública de maqueta |
| GET | `/mockups/admin` | ADMIN | Todas las maquetas con estadísticas |
| GET | `/mockups/admin/statistics` | ADMIN | Estadísticas filtradas (`training_center_id`, `mockup_id`, `from`, `to`) |
| GET | `/mockups/manage` | TEACHER | Maquetas propias del profesor |
| POST | `/mockups/manage` | TEACHER | Crear maqueta |
| PATCH | `/mockups/manage/{mockup_id}` | TEACHER | Editar maqueta |
| DELETE | `/mockups/manage/{mockup_id}` | TEACHER | Eliminar maqueta |
| POST | `/mockups/manage/{mockup_id}/slots` | TEACHER | Crear hueco de disponibilidad |
| POST | `/mockups/manage/{mockup_id}/slots/batch` | TEACHER | Crear huecos en lote (recurrencia) |
| PATCH | `/mockups/manage/{mockup_id}/slots/{slot_id}/cancel` | TEACHER | Cancelar hueco con motivo |
| PATCH | `/mockups/manage/{mockup_id}/slots/bulk-cancel` | TEACHER | Cancelar múltiples huecos |

### Router `reservations` → `/reservations`

| Método | Endpoint | Roles | Descripción |
|---|---|---|---|
| GET | `/reservations/me` | STUDENT | Reservas del alumno actual |
| POST | `/reservations` | STUDENT | Crear reserva (`{ slot_id }`) |
| DELETE | `/reservations/{reservation_id}` | STUDENT | Cancelar reserva propia |
| GET | `/reservations/teacher` | TEACHER | Reservas visibles al profesor (query opcional `?mockup_id=`) |
| PATCH | `/reservations/teacher/bulk-cancel` | TEACHER | Cancelar múltiples reservas con motivo |
| PATCH | `/reservations/{reservation_id}/teacher-cancel` | TEACHER | Cancelar reserva individual con motivo |

**Errores HTTP estándar FastAPI:**
```python
raise HTTPException(status_code=401, detail="Credenciales no válidas")
raise HTTPException(status_code=403, detail="Permisos insuficientes")
raise HTTPException(status_code=404, detail="Recurso no encontrado")
raise HTTPException(status_code=409, detail="Ya existe un registro con ese valor")
```

---

## 9. Frontend (Vue.js SPA + Vite)

### Arquitectura SPA

El frontend es una Single Page Application servida como archivos estáticos por **nginx**. No hay rendering en servidor. Todas las llamadas a la API van desde el browser directamente a FastAPI usando **Axios**.

### Estructura de rutas (Vue Router v4)

```typescript
// src/router/index.ts
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { getAuthToken } from '@/utils/auth'

const routes: RouteRecordRaw[] = [
  { path: '/:locale',       component: () => import('@/pages/HomePage.vue') },
  { path: '/:locale/login', component: () => import('@/pages/LoginPage.vue') },

  // Rutas protegidas (requieren autenticación)
  {
    path: '/:locale',
    component: () => import('@/layouts/MainLayout.vue'),  // Con SiteHeader
    meta: { requiresAuth: true },
    children: [
      { path: 'dashboard',        component: () => import('@/pages/DashboardPage.vue') },
      { path: 'profile',          component: () => import('@/pages/ProfilePage.vue') },
      { path: 'mockups',          component: () => import('@/pages/MockupsPage.vue') },
      { path: 'mockups/:slug',    component: () => import('@/pages/MockupDetailPage.vue') },
      { path: 'reservations',     component: () => import('@/pages/ReservationsPage.vue') },
      // TEACHER
      { path: 'students',         component: () => import('@/pages/StudentsPage.vue') },
      { path: 'teacher/mockups',  redirect: (to) => `/${to.params.locale}/mockups` },  // antes «Mis maquetas»
      // ADMIN
      { path: 'admin',            component: () => import('@/pages/admin/AdminPage.vue') },
      { path: 'admin/centers',    component: () => import('@/pages/admin/CentersPage.vue') },
      { path: 'admin/users',      component: () => import('@/pages/admin/UsersPage.vue') },
      { path: 'admin/mockups',    component: () => import('@/pages/admin/MockupsPage.vue') },
      { path: 'admin/statistics', component: () => import('@/pages/admin/StatisticsPage.vue') },
    ],
  },

  // Redirección raíz → /es
  { path: '/', redirect: '/es' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Navigation guard global: protege rutas con meta.requiresAuth
router.beforeEach((to) => {
  if (to.meta.requiresAuth && !getAuthToken()) {
    const locale = to.params.locale ?? 'es'
    return `/${locale}`
  }
})

export default router
```

### Internacionalización (vue-i18n v9)

```typescript
// src/i18n/index.ts
import { createI18n } from 'vue-i18n'
import eu from './locales/eu.json'
import es from './locales/es.json'
import en from './locales/en.json'

export const i18n = createI18n({
  legacy: false,          // Composition API mode
  locale: detectLocaleFromPath(),
  fallbackLocale: 'es',
  messages: { eu, es, en },
})
```

Los archivos de traducción son JSON en `src/i18n/locales/`:

```json
// es.json (extracto)
{
  "brand_tag": "Gestión de maquetas industriales",
  "nav": { "home": "Inicio", "dashboard": "Panel", "mockups": "Maquetas", ... },
  "login": { "title": "Acceder", "email": "Correo electrónico", ... },
  "dashboard": { "title": "Mi panel", ... },
  "mockups": { "title": "Catálogo de maquetas", ... }
}
```

**Regla:** ninguna cadena visible al usuario puede estar hardcoded en templates. Siempre usar `const { t } = useI18n()` (en `<script setup>`) y `t('seccion.clave')`.

### Fuentes

Cargadas desde Google Fonts vía `<link>` en `index.html` o importadas en el CSS:
- **Body:** `Manrope` → `--font-body`
- **Display/Títulos:** `Space Grotesk` → `--font-display`

### Cliente Axios

```typescript
// src/api/axios.ts
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? "http://localhost:4004",
  withCredentials: true,   // envía cookie JWT si se usa httpOnly cookie
});

// Interceptor: añade Authorization header desde localStorage/cookie
api.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Interceptor: redirige a login en 401
api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401) {
      removeAuthToken();
      window.location.href = `/${getCurrentLocale()}`;
    }
    return Promise.reject(error);
  },
);
```

### Gestión de autenticación en el cliente

```typescript
// src/utils/auth.ts
const TOKEN_KEY = "remaket_token";

export function getAuthToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function removeAuthToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}
```

**Composable `useAuth`:**
```typescript
// src/composables/useAuth.ts
import { ref, computed, onMounted } from 'vue'
import api from '@/api/axios'
import type { AuthUser } from '@/types'

export function useAuth() {
  const user = ref<AuthUser | null>(null)
  const loading = ref(true)

  onMounted(async () => {
    try {
      user.value = (await api.get('/users/me')).data
    } catch {
      user.value = null
    } finally {
      loading.value = false
    }
  })

  return { user, loading, isAuthenticated: computed(() => Boolean(user.value)) }
}
```

**Layout protegido (`MainLayout.vue`):**
```vue
<!-- src/layouts/MainLayout.vue -->
<template>
  <SiteHeader />
  <RouterView />
</template>

<script setup lang="ts">
import SiteHeader from '@/components/SiteHeader.vue'
</script>
```

La protección de acceso se gestiona en el navigation guard global de `src/router/index.ts` (ver sección de rutas).

---

## 10. Componentes Principales

Todos los componentes son Vue SFCs (Single File Components) con Composition API (`<script setup lang="ts">`). No hay distinción server/client (es SPA pura).

| Componente | Descripción |
|---|---|
| `SiteHeader.vue` | Header sticky con nav adaptativa por rol, `UserMenu`, `LanguageSwitcher`, `MobileMenuToggle` |
| `UserMenu.vue` | Dropdown con opciones de perfil y logout |
| `LanguageSwitcher.vue` | Botones `eu / es / en` que navegan a la misma ruta con otro prefijo (usando `useRouter`) |
| `MobileMenuToggle.vue` | Botón hamburguesa + estado de menú abierto (≤ 900px) |
| `LoginModal.vue` | Modal de login con formulario, backdrop blur y cierre |
| `LoginForm.vue` | Formulario con Axios POST `/auth/login`, guarda token en localStorage |
| `LogoutButton.vue` | Borra el token y navega al home |
| `ModalShell.vue` | Contenedor reutilizable para cualquier modal (`<Teleport to="body">` de Vue) |
| `MockupCard.vue` | Tarjeta de maqueta en el catálogo |
| `ReservationButton.vue` | Botón de reserva de un hueco con confirmación |
| `CancelReservationButton.vue` | Cancelar reserva propia del alumno |
| `MockupAvailabilityCalendar.vue` | Calendario mensual de huecos para consulta y reserva |
| `TeacherMockupManagement.vue` | Bloque «De tu centro» de Maquetas: las maquetas del centro (borradores incluidos) con el estado del gateway, sus acciones y «+ Nueva maqueta» |
| `AdminCentersManagement.vue` | CRUD de centros formativos |
| `AdminUsersManagement.vue` | CRUD de usuarios con filtros, paginación, importación CSV |
| `AdminManagement.vue` | Panel admin con estadísticas y accesos rápidos |
| `StudentManagement.vue` | Gestión de alumnos del profesor |
| `ProfileForms.vue` | Formularios de edición de perfil y cambio de contraseña |
| `LoadingSpinner.vue` / `Skeleton.vue` | Estados de carga |

---

## 11. Sistema de Diseño (Tailwind CSS v4)

### Configuración

```js
// frontend/postcss.config.js
module.exports = { plugins: { '@tailwindcss/postcss': {} } };
```

```css
/* frontend/src/styles/globals.css */
@import "tailwindcss";

@theme {
  --color-brand:         #b54420;
  --color-brand-soft:    #efcf9f;
  --color-accent:        #0f6d63;
  --color-ink:           #182126;
  --color-muted:         #3e4a54;
  --color-bg:            #f5efe2;
  --color-surface:       rgba(255, 252, 246, 0.8);
  --color-surface-strong:#fffaf0;
  --color-line:          rgba(24, 33, 38, 0.12);
}

:root {
  --bg: #f5efe2;
  --surface: rgba(255, 252, 246, 0.8);
  --ink: #182126;
  --muted: #3e4a54;
  --line: rgba(24, 33, 38, 0.12);
  --brand: #b54420;
  --accent: #0f6d63;
  --shadow: 0 20px 60px rgba(24, 33, 38, 0.12);
}
```

### Tokens de color

| Token CSS | `@theme` variable | Valor |
|---|---|---|
| `--brand` | `--color-brand` | `#b54420` (naranja teja) |
| `--accent` | `--color-accent` | `#0f6d63` (verde pizarra) |
| `--ink` | `--color-ink` | `#182126` (casi negro) |
| `--muted` | `--color-muted` | `#3e4a54` (gris azulado) |
| `--bg` | `--color-bg` | `#f5efe2` (crema cálido) |
| `--surface` | `--color-surface` | `rgba(255,252,246,0.8)` |
| `--line` | `--color-line` | `rgba(24,33,38,0.12)` |

Desde templates Vue: `class="text-brand"`, `class="bg-accent"`, `class="border-line"`, etc.

### Clases semánticas (`@apply` en `globals.css`)

Las mismas clases que en el stack TypeScript, definidas con `@apply`:

**Layout:** `.app-shell`, `.container`, `.panel`, `.section`, `.stack`, `.card-grid`, `.dashboard-grid`, `.detail-grid`, `.management-grid`

**Tipografía:** `.page-title`, `.lead`, `.eyebrow`

**Componentes UI:** `.button-primary`, `.button-secondary`, `.button-danger`, `.button-login`, `.chip-link`, `.field`, `.form-card`, `.form-grid`, `.alert`, `.alert-success`, `.modal-shell`, `.data-table`, `.btn-icon`, `.btn-icon--danger`, `.stat-card`, `.tag`

**Calendario:** `.calendar-shell`, `.calendar-panel`, `.calendar-grid`, `.calendar-day`, `.calendar-day--selected`, `.calendar-day--today`, `.calendar-pill--slots`, `.calendar-pill--reservations`, `.calendar-pill--cancelled`

**Header:** `.site-header`, `.nav`, `.user-menu`, `.lang-switcher`, `.mobile-menu-toggle`, `.header-collapsible`

**Responsive:** `@media (max-width: 900px)` con `@apply grid-cols-1`, `@apply flex-col`, colapso de nav a menú hamburguesa.

---

## 12. Worker de Emails (Celery)

**Cola:** `reservation-emails`  
**Broker:** Redis (`REDIS_URL`)

```python
# backend/app/worker/celery_app.py
from celery import Celery
from app.config import settings

celery = Celery(
    "remaket",
    broker=settings.redis_url,
    backend=settings.redis_url,
)
celery.conf.task_routes = {
    "app.worker.tasks.send_reservation_email": {"queue": "reservation-emails"},
}
```

```python
# backend/app/worker/tasks.py
@celery.task(name="app.worker.tasks.send_reservation_email", bind=True, max_retries=3)
def send_reservation_email(self, payload: dict):
    """
    payload keys:
      reservation_id, email, student_name, mockup_name,
      starts_at, ends_at, type ('reservation-start' | 'reservation-cancelled'),
      cancellation_reason?, virtual_machine_url?, vm_username?, vm_password?
    """
    try:
        # construir mensaje según type
        # enviar con smtplib o aiosmtplib
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60)
```

**Trigger (en el servicio de reservas):**
```python
# Al crear una reserva o cancelarla:
send_reservation_email.apply_async(
    args=[payload],
    queue="reservation-emails",
    eta=datetime.fromisoformat(payload["starts_at"]),  # diferido al inicio de la reserva
)
```

> **Seguridad:** `virtual_machine_url`, `vm_username` y `vm_password` viajan únicamente en el payload del job Celery hacia el email del alumno reservante. Nunca se devuelven en respuestas de la API REST a usuarios STUDENT ni al frontend público.

---

## 13. Migraciones (Alembic)

```bash
# Crear migración automática a partir de cambios en modelos
alembic revision --autogenerate -m "descripcion del cambio"

# Aplicar migraciones pendientes
alembic upgrade head

# Revertir última migración
alembic downgrade -1
```

```python
# alembic/env.py
from app.models import Base
from app.config import settings

target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", settings.database_url)
```

### Historial de migraciones

| Revisión | Descripción |
|---|---|
| `001` | Esquema inicial: centros, usuarios, maquetas, hijos e imágenes |
| `002` | Campos de contraseña (`must_change_password`, reset token) |
| `003` | Tabla `teaching_resources` |
| `004` | Subtítulos de traducción por idioma para los cuatro recursos |
| `005` | Traducciones multilingües de la maqueta (`mockup_translations`) |
| `006` | `mockups.virtual_machine_url` pasa a nullable |
| `007` | Índices de rendimiento en FKs y filtros reales (aditivo) |
| `008` | `ON DELETE RESTRICT` explícito y CHECK constraints de dominio |
| `009` | Unificación de los cuatro recursos en `mockup_resources` |

> **Nota sobre `009`:** copia los datos conservando los IDs originales y **no
> elimina las tablas antiguas** (`materials`, `practices`,
> `example_developments`, `teaching_resources` y sus traducciones), que quedan
> como red de seguridad. La migración es reversible con `alembic downgrade 008`.

---

## 14. Roles y Permisos

| Rol | Acceso |
|---|---|
| **ADMIN** | Todo. Gestiona centros, todos los usuarios, ve todas las maquetas y estadísticas globales |
| **TEACHER** | Gestiona sus propias maquetas (CRUD completo), huecos de disponibilidad, ve y cancela reservas de sus maquetas, gestiona alumnos de su centro |
| **STUDENT** | Consulta catálogo de maquetas publicadas, reserva huecos disponibles, cancela sus propias reservas futuras |
| **Pública** | Catálogo de maquetas publicadas (sin VM credentials), listado de centros formativos |

**Implementación en FastAPI:**
```python
# Router que requiere rol TEACHER o ADMIN:
@router.get("/manage", response_model=list[ManagedMockupSummary])
def list_managed(
    current_user: User = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    db: Session = Depends(get_db),
):
    ...
```

**Navegación adaptativa en el frontend:** el componente `SiteHeader.vue` usa el composable `useAuth()` para leer el rol del usuario y renderiza los enlaces condicionalmente con `v-if` en el template.

---

## 15. Datos Demo (Seed)

Ejecutar con `python backend/seed.py` (o vía Docker: `docker compose exec api python seed.py`):

| Usuario | Email | Password | Rol |
|---|---|---|---|
| Admin Remaket | `admin@remaket.local` | `ChangeMe123!` | ADMIN |
| Irakasle Demo | `teacher@remaket.local` | `ChangeMe123!` | TEACHER |
| Alumno Demo | `student@remaket.local` | `ChangeMe123!` | STUDENT |

```python
# backend/seed.py
from app.database import SessionLocal
from app.models import TrainingCenter, User, Role, Language, Mockup
from app.services.auth_service import hash_password

def seed():
    db = SessionLocal()
    # upsert TrainingCenter con code="CIFP-DEMO"
    # upsert tres usuarios con los datos de .env
    # upsert mockup demo publicado con slots, materiales y prácticas
    db.commit()
    db.close()
```

Centro demo: `CIFP-DEMO` / "Centro Demo". Los tres usuarios pertenecen a este centro. El seed incluye una maqueta demo publicada con imágenes, recursos (materiales, prácticas, ejemplos y recursos docentes) y huecos de disponibilidad.

---

## 16. Convenciones de Código

### Python (backend)
- Python 3.11+. Type hints en todas las funciones (`def func(x: int) -> str:`).
- Pydantic v2: usar `model_config = ConfigDict(from_attributes=True)` en schemas de respuesta.
- SQLAlchemy 2.x con API declarativa (`DeclarativeBase`).
- Una sesión de BD por request, gestionada como dependencia `Depends(get_db)`.
- Nunca devolver `password_hash` ni credenciales de VM en respuestas de API.
- snake_case para variables, funciones y campos de BD.
- Un archivo por modelo, un archivo por router, un archivo por servicio.
- Lógica de negocio en `services/`, no en routers.
- Errores con `HTTPException(status_code=..., detail="...")`.
- Tests con `pytest` + `httpx.AsyncClient` + PostgreSQL desechable para tests (una transacción por test que se deshace al final).

### TypeScript (frontend)
- TypeScript estricto (`strict: true` en `tsconfig.json`).
- Todos los componentes usan `<script setup lang="ts">` (Composition API).
- No usar `any`. Los tipos de la API deben estar definidos en `src/types/index.ts`.
- `camelCase` para variables y funciones. Los campos que vienen de la API en `snake_case` deben ser transformados o tipados como tal.
- Composables en `src/composables/` para lógica reutilizable (`useAuth`, `useLocale`, `useApi`).
- Separar lógica de llamadas API en `src/api/` (no mezclar Axios con templates).
- Props con tipos explícitos via `defineProps<{ ... }>()` en el `<script setup>`.
- Emits declarados con `defineEmits<{ ... }>()`.

### CSS / Tailwind
- Clases semánticas en `globals.css` con `@apply` para componentes existentes.
- Utility classes directas en templates Vue para nuevos componentes.
- Gradientes complejos y `box-shadow` como CSS puro.
- Sin `!important`.

### Git
- Cambios pequeños y coherentes con el dominio.
- Cada commit debe dejar el build en verde.

---

## 17. Scripts de Desarrollo

### Backend (Python)

```bash
# Crear entorno virtual
python -m venv .venv
source .venv/bin/activate        # Linux/Mac
.venv\Scripts\activate           # Windows

# Instalar dependencias
pip install -r requirements.txt

# Aplicar migraciones
alembic upgrade head

# Poblar datos demo
python seed.py

# Arrancar API en desarrollo (hot reload)
uvicorn app.main:app --reload --port 4004

# Arrancar worker Celery en desarrollo
celery -A app.worker.celery_app worker --loglevel=debug -Q reservation-emails

# Linting y tipos
ruff check .
mypy app/
```

### Frontend (Node.js)

```bash
# Instalar dependencias
npm install

# Desarrollo con hot reload
npm run dev          # Vite en http://localhost:5173

# Build de producción
npm run build        # Genera dist/

# Preview del build
npm run preview

# Lint
npm run lint
```

### Docker Compose

```bash
# Arrancar todo (primera vez)
docker compose up --build -d

# Ver logs
docker compose logs -f api
docker compose logs -f worker
docker compose logs -f web

# Ejecutar migraciones dentro del contenedor
docker compose exec api alembic upgrade head

# Ejecutar seed dentro del contenedor
docker compose exec api python seed.py

# Parar todo
docker compose down
```

---

## 18. Dockerfiles

### Backend (`backend/Dockerfile`)

```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

FROM python:3.12-slim AS runner
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY --from=builder /root/.local /root/.local
COPY ./app ./app
COPY alembic/ alembic/
COPY alembic.ini seed.py ./

ENV PATH=/root/.local/bin:$PATH

# Ejecutar como usuario no root
RUN useradd -m appuser && chown -R appuser /app
USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "4004"]
```

El contenedor `worker` usa el mismo `Dockerfile` pero con CMD:
```
CMD ["celery", "-A", "app.worker.celery_app", "worker", "--loglevel=info", "-Q", "reservation-emails"]
```

### Frontend (`frontend/Dockerfile`)

```dockerfile
# Stage 1: Build
FROM node:22-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Stage 2: Serve con nginx
FROM nginx:alpine AS runner
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

```nginx
# frontend/nginx.conf
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    # SPA fallback: todas las rutas devuelven index.html
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Proxy API para evitar CORS en producción (opcional)
    location /api/ {
        proxy_pass http://api:4004/;
    }
}
```

---

## 19. Estado Funcional y Funcionalidades a Implementar

La funcionalidad objetivo es la misma que el stack TypeScript. El modelo de datos es idéntico. La diferencia es que todo lo que en el stack TypeScript era SSR (Server Components, `requireUser`, `cookies()` de Next.js) pasa a ser llamadas Axios desde el SPA con el composable `useAuth` y navigation guards de Vue Router.

✅ **Funcionalidades a implementar:**
- Home pública multidioma con portada y logos de centros
- Login con JWT; token guardado en `localStorage` como `remaket_token`
- Panel de usuario diferenciado por rol (ADMIN / TEACHER / STUDENT)
- Perfil editable y cambio de contraseña para todos los roles
- Gestión administrativa de centros, administradores y profesorado
- Gestión docente de alumnos (CRUD + importación CSV)
- CRUD completo de maquetas por profesor
- Gestión de huecos de disponibilidad con cancelación motivada
- Creación batch de huecos recurrentes (rango fechas × días semana × franjas horarias)
- Calendario docente mensual con detalle por día
- Filtros docentes por estado, alumno y rango temporal
- Cancelación masiva de huecos y reservas con previsualización de impacto
- Ficha pública de maqueta con materiales, prácticas, ejemplos y calendario
- Reserva y cancelación de reservas por estudiantes
- Vista docente de reservas con cancelación motivada
- Worker Celery con envío de emails de inicio y cancelación de reserva
- Estadísticas filtradas para admin
- Soporte completo eu / es / en en toda la UI

---

## 20. Backlog Priorizado

1. **Exportación de calendario filtrado** (CSV) desde la vista docente.  
   Estrategia: generar CSV en el frontend con datos ya cargados en memoria, sin endpoint adicional.

2. **Previsualización de exportación** antes de descarga (número de filas, rango temporal, columnas).

3. **Persistencia de filtros frecuentes** por profesor en `localStorage`.

4. **Auditoría de cancelaciones masivas** — registro diferenciado de acciones bulk vs. individuales.

---

## 21. Reglas de Seguridad Críticas

- Las credenciales de la VM (`virtual_machine_url`, `vm_username`, `vm_password`) **nunca** se devuelven en endpoints públicos ni en respuestas a usuarios STUDENT. Solo viajan en el payload del job Celery hacia el email del alumno reservante.
- Contraseñas almacenadas con **bcrypt** (cost factor 12), vía `hash_password` y `verify_password` de `app/services/auth_service.py`.
- JWT firmado con PyJWT y el `JWT_SECRET` de entorno con algoritmo `HS256` (`JWT_ALGORITHM` solo admite la familia HS: `HS256`, `HS384` o `HS512`); expiración configurable. Al validar se exige `exp` y `sub` y solo se acepta el algoritmo configurado.
- CORS configurado con `allow_origins=[settings.web_url]` — nunca `"*"` en producción.
- Validación de entrada exclusivamente con Pydantic v2 en todos los endpoints. FastAPI rechaza automáticamente requests con campos inválidos o extra (`extra = "forbid"` en BaseModel).
- Nunca hardcodear credenciales en código; todo vía variables de entorno cargadas con `pydantic-settings`.
- Los Dockerfiles ejecutan con usuario no root (`appuser` / `nginx`).
- TLS 1.3 en producción obligatorio (terminar en el proxy inverso — nginx o Traefik).
- Las dependencias de FastAPI (`require_role`) verifican el rol en cada endpoint; no confiar solo en el frontend para ocultar rutas.
- SQL injection prevenido por el uso de SQLAlchemy ORM (nunca SQL crudo con f-strings).
- XSS prevenido por Vue.js (escape automático en templates). No usar `v-html` salvo casos excepcionales auditados.
