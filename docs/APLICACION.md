# Aplicación Remaket

## Resumen funcional

Remaket permite publicar maquetas industriales, asociarlas a centros formativos, definir franjas de disponibilidad y gestionar reservas de alumnado.

La SPA Vue se sirve bajo un único dominio. La API y los ficheros subidos cuelgan de ese mismo origen mediante los prefijos `/api` y `/files`.

## Roles y permisos

### Administrador

1. Gestiona centros formativos.
2. Gestiona usuarios.
3. Consulta el catálogo administrativo de maquetas y estadísticas.
4. Da de alta los gateways de las maquetas, los asigna a un centro, ve su estado y les pide acciones remotas: reiniciar, reintentar la configuración y enviar su registro. También consulta las copias de su configuración y revisa los cambios hechos a mano (`docs/GATEWAYS.md`).
5. No puede crear, editar ni gestionar franjas de maquetas de profesor.

### Profesor

1. Crea y edita sus propias maquetas.
2. Publica y despublica maquetas.
3. Sube imágenes y documentación PDF.
4. Gestiona franjas horarias y cancelaciones.
5. Gestiona alumnado e importación CSV y Excel.
6. Ve los gateways de su centro y su estado, asigna cada uno a una de sus maquetas y define la red local de cada maqueta (subred, IP del gateway, DHCP y equipos).

### Alumno

1. Consulta maquetas publicadas.
2. Reserva huecos disponibles.
3. Consulta sus reservas.

## Arquitectura técnica final

### Componentes en ejecución

1. `web`: Nginx con la SPA compilada y proxy interno para `/api` y `/files`.
2. `api`: FastAPI con la lógica de negocio.
3. `postgres`: persistencia principal.
4. `garage`: almacenamiento S3 (Garage) de imágenes y PDFs; se inicializa con `scripts/deploy.sh` (ver `docs/DESPLIEGUE.md`).
5. `isard-worker`: crea, da acceso y elimina las máquinas virtuales de las reservas en IsardVDI y mantiene las cuentas de su categoría (`backend/app/workers/isard.py`). Es el único proceso con credenciales de IsardVDI (ver `docs/DESPLIEGUE.md`).
6. `gateway-monitor-worker`: vigila los gateways de las maquetas y avisa por correo de las incidencias (`backend/app/workers/gateway_monitor.py`, ver `docs/GATEWAYS.md`).

### Componentes retirados

1. `redis`
2. `worker` de Celery (el `isard-worker` actual es un proceso propio, sin cola)
3. `mailhog`

## Flujos principales

### Autenticación

1. Login contra `/api/auth/login`.
2. Persistencia del JWT en el frontend.
3. Resolución del usuario autenticado en backend para cada petición protegida.

### Suplantación («Iniciar sesión como»)

Para ayudar a un centro, la administración puede ver y usar ReMaKET tal como lo ve otro usuario, sin pedirle la contraseña.

1. En **Administración → Usuarios**, el botón «Iniciar sesión como» de cada usuario activo que no sea administrador llama a `POST /api/auth/impersonate/{user_id}` (solo `ADMIN`).
2. La API devuelve un JWT del usuario con el claim `act` = `{"sub": <id del administrador>}` (RFC 8693) y una validez de 1 hora (`IMPERSONATION_TTL_SECONDS`). El resto de la API lo trata como el token del usuario: se tienen sus permisos, no los del administrador.
3. El token deja de valer al caducar, si el administrador se desactiva o pierde el rol, o si el usuario pasa a ser administrador. No se puede suplantar a un administrador ni encadenar suplantaciones.
4. Mientras se suplanta, la API rechaza con 403 cambiar la contraseña (`/users/me/password` y `/users/me/force-change-password`) y sincronizarla con IsardVDI (`/users/me/linked-accounts/{provider}/sync`). El email no se puede cambiar desde `/users/me`, y la recuperación de contraseña no usa sesión.
5. La web guarda la suplantación por pestaña (`sessionStorage`), sin tocar el token del administrador (`localStorage`): las demás pestañas siguen con la sesión propia. Un aviso fijo muestra a quién se suplanta y hasta cuándo, con «Volver a mi sesión», que llama a `DELETE /api/auth/impersonate` para registrar el fin. Si el token caduca, la pestaña vuelve sola a la sesión del administrador.
6. Auditoría: el log de la API (`docker compose logs api`) registra con el prefijo `AUDIT` el inicio (`impersonation.start`: quién, a quién, hasta cuándo), el fin (`impersonation.stop`) y cada petición hecha durante la suplantación (`impersonation.request`, con el método y la ruta). El JWT no tiene estado y no se puede revocar antes de caducar: cerrar la pestaña sin «Volver a mi sesión» no deja registro del fin, pero el token caduca a la hora.

### Gestión de maquetas

1. La gestión docente vive en `/teacher/mockups`.
2. Las operaciones de escritura se hacen contra `/api/mockups/manage`.
3. La autorización se valida tanto en frontend como en backend.

### Ficheros

1. El frontend sube imágenes o PDFs a `/api/files/upload`.
2. El backend almacena en Garage (S3, bucket privado).
3. Los recursos se sirven desde `/files/...`.
4. El frontend normaliza URLs heredadas para resolverlas siempre contra el origen actual.

### Importación de alumnado

1. Se aceptan CSV, TXT y Excel `.xlsx`.
2. El frontend convierte Excel a CSV antes del envío.
3. El backend normaliza cabeceras como `Nombre`, `Apellido` y `Email`.

## Estructura del proyecto

```text
backend/
  app/
    auth/
    models/
    routers/
    schemas/
    services/
    config.py
    database.py
    main.py
  alembic/
  Dockerfile
  requirements.txt
  requirements-dev.txt
  seed.py

frontend/
  public/
  src/
    api/
    components/
    composables/
    i18n/
    layouts/
    pages/
    router/
    styles/
    types/
    utils/
  .env.example
  Dockerfile
  nginx.conf
  package.json

docs/
  APLICACION.md
  DESPLIEGUE.md

docker-compose.yml
.env.example
README.md
```

## Modelo de datos

El esquema vive en `backend/app/models/` y se versiona con Alembic
(`backend/alembic/versions/`). Entidades principales:

- `training_centers` — centros formativos.
- `users` — usuarios (ADMIN / TEACHER / STUDENT), con centro y preferencia de idioma.
- `mockups` — maquetas, con sus traducciones (`mockup_translations`) e imágenes
  (`mockup_images`).
- `mockup_resources` — recursos de la maqueta en una **única tabla polimórfica**
  discriminada por `kind`: `MATERIAL`, `PRACTICE`, `EXAMPLE` y
  `TEACHING_RESOURCE`. Sus textos por idioma viven en
  `mockup_resource_translations`. Los materiales usan `resource_type` (PDF/URL/VIDEO)
  y `url`; las prácticas, ejemplos y recursos docentes usan `pdf_url`.
- `availability_slots` — huecos de disponibilidad con aforo (`capacity`).
- `reservations` — reservas de alumnado; `UNIQUE(slot_id, student_id)` evita
  la doble reserva y el servicio bloquea el hueco para respetar el aforo.
- `vm_deployments` — máquina virtual de IsardVDI de cada reserva (una por
  reserva) y su ciclo de vida (`PENDING` → `PROVISIONING` → `READY` →
  `CLEANING` → `CLEANED`, o `FAILED`). El enlace de acceso no se guarda.
- `isard_templates` — copia del catálogo de plantillas de IsardVDI que mantiene
  el worker, con el propietario de cada una; una plantilla pertenece al centro
  del profesor que la creó.
- `linked_accounts` — cuenta de cada profesor o administrador en IsardVDI y su
  estado (pendiente, vinculada, error, desactivada).
- `password_outbox` — contraseñas pendientes de aplicar en IsardVDI, cifradas
  con la clave pública del worker (la API no puede leerlas). Una por usuario:
  la más reciente sustituye a la pendiente, y el worker solo la borra si aún es
  la que ha aplicado (si llegó otra mientras tanto, la aplica en el siguiente
  ciclo).
- `mockups.isard_user_id` — usuario de IsardVDI de cada maqueta, dueño de las
  máquinas de sus reservas.

El API mantiene los cuatro buckets separados (`materials`, `practices`,
`examples`, `teaching_resources`) aunque compartan tabla: la unificación es
interna. Añadir un nuevo tipo de recurso solo requiere un valor más en el enum
`ResourceKind`, sin nuevas tablas ni migraciones.

## Variables de entorno

### Backend

Variables documentadas en `.env.example`:

1. `DATABASE_URL` (el backend usa psycopg 3; una URL `postgresql://` se convierte en `postgresql+psycopg://`)
2. `JWT_SECRET`
3. `JWT_ALGORITHM`
4. `JWT_EXPIRES_IN_SECONDS`
5. `API_PORT`
6. `WEB_URL`
7. `SMTP_HOST`
8. `SMTP_PORT`
9. `SMTP_USER`
10. `SMTP_PASS`
11. `SMTP_FROM`
12. `S3_ENDPOINT`
13. `S3_PORT`
14. `S3_ACCESS_KEY`
15. `S3_SECRET_KEY`
16. `S3_BUCKET`
17. `S3_REGION`
18. `GARAGE_RPC_SECRET`
19. `GARAGE_ADMIN_TOKEN`
20. `GARAGE_CAPACITY`
21. `ISARD_LEAD_MINUTES`, `ISARD_GRACE_MINUTES`, `ISARD_MAX_CONCURRENT_VMS` (calendario y capacidad de las máquinas virtuales)
22. `ISARD_LOGIN_URL`, `ISARD_PASSWORD_PUBLIC_KEY` (cuentas vinculadas del profesorado)
23. `GATEWAY_API_URL`, `GATEWAY_HEARTBEAT_SECONDS`, `GATEWAY_ENROLLMENT_HOURS`, `GATEWAY_PUBLISHED_POOL`, `GATEWAY_PUBLISHED_PREFIX`, `GATEWAY_ISARD_NETWORK`, `GATEWAY_SECRETS_KEY`, `GATEWAY_MONITOR_INTERVAL_SECONDS`, `GATEWAY_BACKUP_MINUTES`, `GATEWAY_BACKUP_KEEP`, `GATEWAY_MANAGEMENT_NETWORKS` (gateways de las maquetas, ver `docs/GATEWAYS.md`)

Las credenciales de IsardVDI (`ISARD_ENABLED`, `ISARD_BASE_URL`, `ISARD_USERNAME`,
`ISARD_PASSWORD`, `ISARD_PASSWORD_PRIVATE_KEY`…) no van en `.env` sino en
`isard.env` (ver `isard.env.example`), que solo carga el worker.

### Frontend local

`frontend/.env.example` define:

1. `VITE_API_URL=/api`

## Dependencias

### Runtime backend

`backend/requirements.txt` contiene solo dependencias necesarias para ejecutar la aplicación.

### Desarrollo backend

`backend/requirements-dev.txt` contiene herramientas auxiliares de prueba y validación.

## Observaciones operativas

1. El flujo de envío de correos no está activado todavía en la aplicación.
2. La configuración SMTP se mantiene para una futura integración corporativa.
3. `seed.py` es solo para entornos locales o de demostración.
4. Los recursos subidos se sirven desde el mismo origen para evitar problemas de host, puerto o esquema.
