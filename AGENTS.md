# Remaket – Project Guidelines (Stack Python)

## Architecture

Proyecto con separación backend / frontend:

- `backend/` — FastAPI (Python 3.11+), SQLAlchemy 2.x ORM, Alembic, Celery worker
- `frontend/` — Vue.js 3 SPA (Vite, Composition API, TypeScript)

Infraestructura: Docker Compose con PostgreSQL 15, Redis 7, Garage (almacenamiento S3) y MailHog.

## Code Style

### Backend (Python)
- Python 3.11+ con type hints en todas las funciones.
- Pydantic v2 para validación de entrada y serialización de respuesta.
- SQLAlchemy 2.x con API declarativa (`DeclarativeBase`); una sesión por request vía `Depends(get_db)`.
- Lógica de negocio en `services/`, no en routers. Controllers (routers) delgados.
- snake_case para variables, funciones y campos de base de datos.
- Errores con `HTTPException(status_code=..., detail="...")`.

### Frontend (Vue.js)
- TypeScript estricto (`strict: true`) en todo el frontend.
- Todos los componentes son Vue SFCs con `<script setup lang="ts">` (Composition API).
- Composables en `src/composables/` para lógica reutilizable (`useAuth`, `useLocale`, `useApi`).
- Imports de tipos y funciones de API desde `src/api/` y `src/types/`.
- **Tailwind CSS v4** para estilos: `globals.css` define las clases semánticas mediante `@apply`; nuevos componentes pueden usar utility classes directamente en templates. Los tokens de diseño (`:root`) y gradientes complejos se mantienen en CSS puro.

## Conventions

- Soporte multidioma obligatorio: euskera (eu), castellano (es), inglés (en). Toda cadena visible al usuario pasa por `src/i18n/locales/{eu,es,en}.json` mediante `const { t } = useI18n()`.
- No exponer URL ni credenciales de la VM a alumnos fuera del flujo controlado de reserva y email (solo viajan en jobs Celery → email).
- CORS configurado con `allow_origins=[settings.web_url]`; nunca `"*"` en producción.
- Priorizar cambios pequeños, coherentes con el dominio y listos para Docker Compose.
- Seed demo: admin@remaket.local, teacher@remaket.local, student@remaket.local / ChangeMe123!

## Build & Test

```bash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate   # (Windows)
pip install -r requirements.txt
alembic upgrade head
python seed.py
uvicorn app.main:app --reload --port 4004

# Frontend
cd frontend
npm install
npm run dev      # Vite en :5173

# Docker (entorno completo)
docker compose up --build -d
docker compose exec api alembic upgrade head
docker compose exec api python seed.py
```

## Skills

Este proyecto dispone de skills especializados en `python-stack/skills/`:

- **python-expert** — Desarrollo FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic y Celery.
- **vue-expert** — Desarrollo Vue.js 3 SPA con Vite, TypeScript, vue-i18n y Axios.
- **ux-designer** — Diseño UX/UI, accesibilidad WCAG, CSS responsive y design systems con Vue templates.
- **cybersecurity** — Seguridad web, OWASP Top 10, autenticación JWT en FastAPI, CORS y hardening Docker.
- **db-architect** — Diseño y optimización de bases de datos PostgreSQL con SQLAlchemy ORM y Alembic.
- **docs-maintainer** — Mantenimiento de la documentación del proyecto: resumen ejecutivo, estructura de BBDD, manual de usuario, referencia API y guía de despliegue.
