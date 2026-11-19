# Remaket

Remaket es una plataforma de gestión y reserva de maquetas industriales para centros formativos. La aplicación soporta tres idiomas y tres perfiles de usuario: administrador, profesor y alumno.

## Estado actual

Tras la limpieza del proyecto, la aplicación queda estandarizada sobre una arquitectura mínima:

| Capa | Tecnología |
| ---- | ---------- |
| Frontend | Vue 3 · TypeScript · Vite · Nginx |
| Backend | FastAPI · SQLAlchemy · Alembic |
| Base de datos | PostgreSQL 15 |
| Ficheros | Garage (S3) |

Elementos retirados del runtime principal:

1. Redis
2. Celery / worker
3. MailHog
4. Compose duplicado de infraestructura mínima

## Arranque rápido

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api alembic upgrade head
docker compose exec api python seed.py
```

URLs locales:

1. Aplicación: `http://localhost:3003`
2. API health: `http://localhost:3003/api/health`
3. Swagger: `http://localhost:3003/api/docs`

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

Cada pull request y cada push a `main` ejecutan el workflow [CI](.github/workflows/ci.yml): lint, tests unitarios de backend y frontend en varias versiones de Python y Node, build del frontend y verificación de las migraciones contra PostgreSQL real.

Los mismos pasos se ejecutan en local con `make` (Linux, macOS o WSL):

```bash
make setup   # entorno del backend (Python de .python-version) + dependencias del frontend
make ci      # lint + tests + build + migraciones
make help    # lista de objetivos
```

## Usuarios demo locales

| Rol | Email | Contraseña |
| --- | ----- | ---------- |
| Admin | `admin@remaket.local` | `ChangeMe123!` |
| Profesor | `teacher@remaket.local` | `ChangeMe123!` |
| Alumno | `student@remaket.local` | `ChangeMe123!` |

## Documentación

1. [docs/APLICACION.md](docs/APLICACION.md)
2. [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md)

## Comandos útiles

```bash
docker compose logs -f api
docker compose logs -f web
docker compose down
docker compose down -v
docker compose exec api alembic revision --autogenerate -m "descripcion"
```
