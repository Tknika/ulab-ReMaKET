# Remaket

Remaket es una plataforma de gestión y reserva de maquetas industriales para centros formativos. La aplicación soporta tres idiomas y tres perfiles de usuario: administrador, profesor y alumno.

## Estado actual

Tras la limpieza del proyecto, la aplicación queda estandarizada sobre una arquitectura mínima:

| Capa | Tecnología |
| ---- | ---------- |
| Frontend | Vue 3 · TypeScript · Vite · Nginx |
| Backend | FastAPI · SQLAlchemy (psycopg 3) · Alembic |
| Base de datos | PostgreSQL 15 |
| Ficheros | Garage (S3) |

Elementos retirados del runtime principal:

1. Redis
2. Celery / worker
3. MailHog
4. Compose duplicado de infraestructura mínima

## Arranque rápido

Requisitos: Docker con Compose v2, `make` y `openssl` (Linux, macOS o WSL).

```bash
make env   # crea .env con secretos aleatorios (no sobrescribe uno existente)
make up    # levanta el stack completo y espera a que esté sano
```

`make up` inicializa Garage, aplica las migraciones y carga los datos demo automáticamente. Incluye Mailpit, que captura todos los correos que envía la aplicación sin entregarlos a nadie.

URLs locales:

1. Aplicación: `http://localhost:3003`
2. API health: `http://localhost:3003/api/health`
3. Swagger: `http://localhost:3003/api/docs`
4. Correos (Mailpit): `http://localhost:8025`

Otros comandos: `make down` (parar), `make logs`, `make ps`, `make smoke` (prueba de humo) y `make reset` (parar y borrar los datos).

## Desarrollo local

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python seed.py
uvicorn app.main:app --reload --port 4004
```

Frontend:

```bash
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

## Calidad y CI

Cada pull request y cada push a `main` ejecutan el workflow [CI](.github/workflows/ci.yml): lint, tests unitarios de backend (contra PostgreSQL) y frontend en varias versiones de Python y Node, build del frontend y verificación de las migraciones contra PostgreSQL real.

Los mismos pasos se ejecutan en local con `make` (Linux, macOS o WSL):

```bash
make setup   # entorno del backend (Python de .python-version) + dependencias del frontend + hooks de pre-commit
make ci      # lint + tests + build + migraciones (los tests del backend y las migraciones necesitan Docker)
make up && make test-integration   # tests de integración contra el stack completo
make chr && make test-chr   # de punta a punta con MikroTik virtuales (CHR); ver docs/GATEWAYS.md
make contract   # regenera los tipos TypeScript de la API tras cambiar un esquema del backend
make help    # lista de objetivos
```

`make setup` activa también [pre-commit](https://pre-commit.com): antes de cada commit se buscan secretos, ficheros `.env` y errores de ruff en los ficheros modificados.

Dependabot abre PRs de actualización de dependencias los días 1 y 15 de cada mes ([configuración](.github/dependabot.yml)).

## Usuarios demo locales

| Rol | Email | Contraseña |
| --- | ----- | ---------- |
| Admin | `admin@remaket.local` | `ChangeMe123!` |
| Profesor | `teacher@remaket.local` | `ChangeMe123!` |
| Alumno | `student@remaket.local` | `ChangeMe123!` |

## Documentación

1. [docs/APLICACION.md](docs/APLICACION.md)
2. [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md)
3. [deploy/ansible/README.md](deploy/ansible/README.md): instalación y actualización de un servidor con Ansible
3. [docs/GATEWAYS.md](docs/GATEWAYS.md): gateways (MikroTik) de las maquetas remotas (diseño)
   - [docs/GUIA-GATEWAYS-APROVISIONAMIENTO.md](docs/GUIA-GATEWAYS-APROVISIONAMIENTO.md): preparar y atender un gateway (administración)
   - [docs/GUIA-GATEWAYS-PROFESORADO.md](docs/GUIA-GATEWAYS-PROFESORADO.md): conectarlo, asignarlo y definir la red de la maqueta (profesorado)

## Comandos útiles

```bash
make logs                       # logs del stack de desarrollo
make down                       # parar (conserva los datos)
make reset                      # parar y borrar los datos (pide confirmación)
docker compose -p remaket-dev -f docker-compose.yml -f compose.dev.yml \
  exec api alembic revision --autogenerate -m "descripcion"
```
