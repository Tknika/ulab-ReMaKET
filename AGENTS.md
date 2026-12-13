# Remaket – Project Guidelines (Stack Python)

## Architecture

Proyecto con separación backend / frontend:

- `backend/` — FastAPI (Python 3.12), SQLAlchemy 2.x ORM con psycopg 3, Alembic
- `frontend/` — Vue.js 3 SPA (Vite, Composition API, TypeScript)

Infraestructura: Docker Compose con PostgreSQL 15, Garage (almacenamiento S3), `api` (uvicorn), `isard-worker` (máquinas virtuales y cuentas en IsardVDI, `python -m app.workers.isard`), `gateway-monitor-worker` (avisos de los gateways de las maquetas, `python -m app.workers.gateway_monitor`), `retention-worker` (borra los datos con plazo de conservación cumplido, como el historial de suplantaciones, `python -m app.workers.retention`) y `web` (Nginx).
No hay Redis, Celery ni MailHog: el email se envía por SMTP de forma síncrona y best-effort desde `app/services/notifications.py`.

## Code Style

### Backend (Python)
- Python 3.12 (referencia en `.python-version`; el CI prueba también 3.13) con type hints en todas las funciones.
- Pydantic v2 para validación de entrada y serialización de respuesta.
- SQLAlchemy 2.x con API declarativa (`DeclarativeBase`); una sesión por request vía `Depends(get_db)`.
- Lógica de negocio en `services/`, no en routers. Controllers (routers) delgados.
- snake_case para variables, funciones y campos de base de datos.
- Errores con `HTTPException(status_code=..., detail="...")`.
- Lint con ruff y las reglas fijadas en `ruff.toml` (raíz del repo): errores, orden de imports, modismos de Python 3.12 (pyupgrade), errores probables (bugbear), simplificaciones, reglas de ruff, fechas sin zona horaria, asyncio, `except Exception` genéricos y seguridad (bandit, sin los tests), con líneas de hasta 120 caracteres. `ruff check --fix` corrige casi todo. Activar reglas nuevas es un cambio propio, con sus correcciones.

### Frontend (Vue.js)
- TypeScript estricto (`strict: true`) en todo el frontend.
- Todos los componentes son Vue SFCs con `<script setup lang="ts">` (Composition API).
- Composables en `src/composables/` para lógica reutilizable (`useAuth`, `useLocale`, `useApi`).
- Imports de tipos y funciones de API desde `src/api/` y `src/types/`. Los tipos de la API son alias de `src/types/api.generated.ts` (generado, no editar a mano).
- Los datos se leen con TanStack Query (`useQuery`) y una clave de `src/queries/keys.ts`; `src/queries/events.ts` dice qué evento del servidor invalida cada clave, y las pantallas no saben que existe el stream. Las acciones siguen en `src/api/` y, al terminar, invalidan su clave. No se añade *polling* ni temporizadores de refresco: un estado que cambia solo con la hora se resuelve con un único `setTimeout` a esa hora.
- **Tailwind CSS v4** para estilos: `globals.css` define las clases semánticas mediante `@apply`; nuevos componentes pueden usar utility classes directamente en templates. Los tokens de diseño (`:root`) y gradientes complejos se mantienen en CSS puro.

## Conventions

- Soporte multidioma obligatorio: euskera (eu), castellano (es), inglés (en). Toda cadena visible al usuario pasa por `src/i18n/locales/{eu,es,en}.json` mediante `const { t } = useI18n()`.
- Enlace de acceso a la VM: lo obtiene el worker cuando se abre el acceso del alumno y solo se entrega por dos vías: el correo (vía `app/services/notifications.py`) y el botón de la reserva en ReMaKET, que solo ven el alumno de la reserva y el profesorado del centro de la maqueta. Se guarda en `vm_deployments.access_url` solo mientras dura el acceso y se borra al cortarlo (a partir de ahí tampoco funcionaría: la máquina se oculta y se elimina).
- Workers: uno por integración o tarea, en `app/workers/<nombre>.py` y con servicio `<nombre>-worker`; se nombran por el sistema con el que hablan o por lo que hacen, y cada uno carga solo sus credenciales.
- IsardVDI: solo `isard-worker` habla con IsardVDI y solo él carga sus credenciales (`isard.env`). La API nunca construye un `IsardClient`: lee lo que el worker deja en la base de datos (p. ej. `isard_templates`, `linked_accounts`). El worker es Manager de la categoría de ReMaKET y mantiene sus grupos y cuentas (`app/services/isard_directory.py`); ReMaKET es la fuente de verdad.
- Gateways de las maquetas (MikroTik): el gateway llama a la API (`/gateways/*`, autenticado con su secreto) y ReMaKET nunca entra en él: sin túnel de gestión ni credenciales para conectarse a los gateways. Los scripts de RouterOS se generan en `app/integrations/routeros/`; diseño y decisiones en `docs/GATEWAYS.md`.
- Copias de seguridad del servidor: externas a la aplicación. Las configura el playbook (rol `backup`, `restore.yml`) y las hacen `scripts/backup.sh` y `scripts/restore.sh` con los servicios del perfil `backup`; solo `backup-restic` carga `backup.env`. ReMaKET únicamente registra cada copia (`python -m app.cli.backup_report`), la muestra a la administración y avisa de los fallos: nunca guarda ni recibe credenciales del repositorio. Ver «Copias de seguridad» en `docs/DESPLIEGUE.md`.
- Contraseñas: nunca se guardan en claro. Para sincronizarlas con IsardVDI, la API las cifra con la clave pública del worker (`app/sealing.py`, `linked_accounts.queue_password`) en los puntos donde las ve en claro; un flujo nuevo que fije contraseñas debe hacer lo mismo.
- Tiempo real: todo cambio de estado visible se declara con `register(...)` en el paquete `app/events/`, en el módulo de su interesado (`screens.py` para las pantallas, `<nombre>_worker.py` para el trabajo de un worker; tras una sentencia masiva de Core, `events.touch`), y los eventos solo llevan tipo e ids, nunca datos. Un worker que escucha declara `EVENT_TOKEN` y su módulo de reglas se importa en `app/events/__init__.py`. No se añade *polling* en el frontend. Ver «Actualización en tiempo real» en `docs/APLICACION.md`.
- CORS configurado con `allow_origins=[settings.web_url]`; nunca `"*"` en producción.
- Priorizar cambios pequeños, coherentes con el dominio y listos para Docker Compose.
- Mensajes de commit y títulos de PR con [Conventional Commits](https://www.conventionalcommits.org/es/): `tipo(ámbito): descripción` en castellano, p. ej. `feat(backend): …`, `fix(frontend): …`, `test(backend): …`. Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `ci`, `build`, `chore`. Ámbito opcional: `backend`, `frontend`, `deploy`, `deps`… Títulos cortos que digan qué cambia, sin artículos ni explicaciones (`test(backend): suite contra PostgreSQL`); el detalle va en el cuerpo. Los PR se mergean con squash y el título del PR es el mensaje del commit, así que el título ya lleva el formato; el cuerpo resume los cambios y cierra el issue (`Closes #N`). El mensaje del squash no es el resumen de commits que propone GitHub ni la descripción del PR: es el título con `(#N)` y un cuerpo corto en texto plano (qué cambia, por qué y cómo se prueba). Un agente que deje un PR listo para mergear (CI en verde) lo propone ya redactado. Dependabot usa `build(deps)` y `ci(deps)` (`.github/dependabot.yml`), con su texto en inglés.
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

# Docker (entorno completo: app + Mailpit + datos demo)
make env    # .env con secretos aleatorios (solo la primera vez)
make up     # storage-init + migrate + seed se ejecutan solos
make smoke  # prueba de humo a través de nginx
```

`docker-compose.yml` es el stack de producción (incluye los servicios de un solo uso `storage-init` y `migrate`). `compose.dev.yml` añade Mailpit (SMTP falso, UI en :8025) y `seed`; se usa con `make up` bajo el proyecto `remaket-dev` y nunca en producción. `compose.staging.yml` añade solo Mailpit para un servidor público de pruebas (lo activa el playbook con `remaket_environment: staging`). Un servicio nuevo que use la imagen del backend (p. ej. un worker nuevo) debe reutilizar el ancla `x-backend` y depender de `migrate` con `condition: service_completed_successfully`. Las imágenes de la API y de la web se construyen con la misma versión (build arg `REMAKET_VERSION`, el commit; la fijan `make up`, `scripts/deploy.sh` y el playbook): la web avisa de una versión nueva cuando no coinciden (ver «Versión desplegada» en `docs/DESPLIEGUE.md`).

Despliegue en servidores: playbook de Ansible en `deploy/ansible/` (instalación y actualizaciones con copia y vuelta atrás; ver su README). Asume una máquina ya creada y accesible por SSH. Cualquier paso manual nuevo del despliegue debe acabar en el playbook; una variable o secreto nuevo basta con añadirlo a `.env.example` (y, si es un secreto, a `secret_for` de `scripts/init-env.sh`): el playbook lo añade al `.env` de los servidores existentes.

## Calidad y CI

`.github/workflows/ci.yml` se ejecuta en cada pull request y en cada push a `main`. Cada paso es un objetivo del `Makefile`, así que se reproduce en local:

```bash
make setup            # backend/.venv con el Python de .python-version + npm ci + hooks de pre-commit
make lint             # ruff (backend) + vue-tsc (frontend) + ansible-lint (deploy/ansible)
make test             # pytest (PostgreSQL desechable en Docker) + vitest
make test-migrations  # Alembic contra un PostgreSQL desechable en Docker
make build-frontend   # vite build
make check-contract   # los tipos TS del frontend coinciden con el OpenAPI del backend
make ci               # todo lo anterior
make up && make smoke # lo que hace el job `stack`: stack completo + prueba de humo…
make test-integration # …y tests de integración contra ese stack
make chr && make test-chr  # lo que hace el job `chr`: de punta a punta con MikroTik virtuales (ver docs/GATEWAYS.md)
```

Reglas:

- Todo cambio en `app/models/` necesita su migración en `alembic/versions/`. `make test-migrations` ejecuta `alembic check` y falla si modelos y migraciones divergen.
- Las tablas legacy que conserva la migración 009 están excluidas en `alembic/env.py` (`LEGACY_TABLES`). Cuando una migración las elimine, quitarlas también de esa lista.
- Contrato backend ↔ frontend: tras cambiar un esquema de `backend/app/schemas/` (o la firma de un endpoint), ejecutar `make contract`, commitear `frontend/src/types/api.generated.ts` y corregir lo que señale `make lint-frontend`. Un tipo nuevo de la API se expone en `frontend/src/types/index.ts` como alias (`Schemas['...']`), nunca como interfaz escrita a mano.
- pre-commit (`.pre-commit-config.yaml`, activado por `make setup`): antes de cada commit busca secretos (gitleaks), claves privadas, ficheros `.env` o muy grandes y errores de ruff. Si bloquea un commit, corregir la causa; `--no-verify` solo en casos justificados.
- Dependabot (`.github/dependabot.yml`) abre PRs agrupados los días 1 y 15 de cada mes: por ecosistema, uno con menores y parches (`*-menores`, se mergea si el CI pasa) y otro con todas las versiones mayores (`*-mayores`, suele requerir cambios y puede quedarse abierto como recordatorio); los de seguridad (`*-seguridad`) llegan en cuanto se publica el aviso. No rebasa automáticamente: comentar `@dependabot rebase` antes de revisar un PR desactualizado. Si actualiza la imagen de PostgreSQL de `docker-compose.yml`, alinear también las de `.github/workflows/ci.yml`, `scripts/check-migrations.sh` y `scripts/test-backend.sh`.
- Versiones de referencia: Python en `.python-version` (y en las imágenes `python:` de `backend/Dockerfile` y de `fake-isard` en `compose.dev.yml`), Node en `.nvmrc`, imágenes Docker con versión exacta. Se actualizan en un PR propio para que el CI las valide.
- Los tests unitarios del backend usan PostgreSQL, como producción: `make test-backend` levanta uno desechable en Docker, o usa el servidor de `TEST_DATABASE_URL` (el CI). La suite crea en él su propia base de datos con `alembic upgrade head` y ejecuta cada test en una transacción que se deshace al acabar, así que el código puede hacer `commit()`. Para lanzar pytest a mano, exportar `TEST_DATABASE_URL`. El código de producción no lleva ramas por dialecto para los tests.
- Tests de integración (`tests/integration/`): caja negra por HTTP a través de nginx y Mailpit, sin importar código del backend. Todo flujo de negocio nuevo (endpoint, permiso, correo) debe tener aquí su test. Cada test crea sus propios datos con la fixture `world` y busca los correos por destinatario, así que no dependen del orden. Dejan datos en el stack de desarrollo: `make reset` lo limpia.

## Skills

Este proyecto dispone de skills especializados en `skills/`:

- **python-expert** — Desarrollo FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic y Celery.
- **vue-expert** — Desarrollo Vue.js 3 SPA con Vite, TypeScript, vue-i18n y Axios.
- **ux-designer** — Diseño UX/UI, accesibilidad WCAG, CSS responsive y design systems con Vue templates.
- **cybersecurity** — Seguridad web, OWASP Top 10, autenticación JWT en FastAPI, CORS y hardening Docker.
- **db-architect** — Diseño y optimización de bases de datos PostgreSQL con SQLAlchemy ORM y Alembic.
- **docs-maintainer** — Mantenimiento de la documentación del proyecto: resumen ejecutivo, estructura de BBDD, manual de usuario, referencia API y guía de despliegue.
