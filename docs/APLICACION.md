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
5. Consulta el estado de las copias de seguridad del servidor (solo lectura: las hace y configura el servidor, no ReMaKET) y recibe un correo cuando una falla (`docs/DESPLIEGUE.md`, «Copias de seguridad»).
6. No puede crear, editar ni gestionar franjas de maquetas de profesor.
7. Puede iniciar sesión como cualquier usuario que no sea administrador, con acceso completo, para ayudarle (ver [Suplantación](#suplantación-iniciar-sesión-como)), y consulta en **Administración → Suplantaciones** el historial de todas las suplantaciones, también las del profesorado.

### Profesor

1. Crea y edita sus propias maquetas.
2. Publica y despublica maquetas.
3. Sube imágenes y documentación PDF.
4. Gestiona franjas horarias y cancelaciones.
5. Gestiona alumnado e importación CSV y Excel.
6. Ve los gateways de su centro y su estado, asigna cada uno a una de sus maquetas y define la red local de cada maqueta (subred, IP del gateway, DHCP y equipos).
7. Puede ver ReMaKET como un alumno de su centro, en solo lectura, para ayudarle (ver [Suplantación](#suplantación-iniciar-sesión-como)).

### Alumno

1. Consulta maquetas publicadas.
2. Reserva huecos disponibles.
3. Consulta sus reservas.
4. La administración (con acceso completo) y el profesorado de su centro (en solo lectura) pueden entrar en su cuenta para ayudarle, sin su contraseña. Queda registrado en la auditoría.

## Arquitectura técnica final

### Componentes en ejecución

1. `web`: Nginx con la SPA compilada y proxy interno para `/api` y `/files`.
2. `api`: FastAPI con la lógica de negocio.
3. `postgres`: persistencia principal.
4. `garage`: almacenamiento S3 (Garage) de imágenes y PDFs; se inicializa con `scripts/deploy.sh` (ver `docs/DESPLIEGUE.md`).
5. `isard-worker`: crea, da acceso y elimina las máquinas virtuales de las reservas en IsardVDI y mantiene las cuentas de su categoría (`backend/app/workers/isard.py`). Es el único proceso con credenciales de IsardVDI (ver `docs/DESPLIEGUE.md`).
6. `gateway-monitor-worker`: vigila los gateways de las maquetas y avisa por correo de las incidencias (`backend/app/workers/gateway_monitor.py`, ver `docs/GATEWAYS.md`).
7. `retention-worker`: cada hora borra los datos que han superado su plazo de conservación; hoy, el historial de suplantaciones de más de `IMPERSONATION_RETENTION_DAYS` días (`backend/app/workers/retention.py`). Sin credenciales externas ni bloqueo: borrar es idempotente.

Las copias de seguridad del servidor no son un componente de la aplicación: las hace `scripts/backup.sh` desde un temporizador del servidor, con los servicios `backup-files` y `backup-restic` del perfil `backup` (no arrancan con `up`), y las registra en ReMaKET al terminar con `python -m app.cli.backup_report` (ver `docs/DESPLIEGUE.md`).

La API y los workers se avisan de los cambios por PostgreSQL (`LISTEN/NOTIFY`), y la API se los pasa a la web en tiempo real (ver [Actualización en tiempo real](#actualización-en-tiempo-real)).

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

Para ayudar a alguien, la administración y el profesorado pueden ver ReMaKET tal como lo ve otro usuario, sin pedirle la contraseña. Quién puede suplantar a quién está en `backend/app/auth/impersonation.py`:

| Quién suplanta | A quién | Alcance | Dónde |
|---|---|---|---|
| Administración | Cualquier usuario activo que no sea administrador | Completo (puede actuar en su nombre, p. ej. reservar) | **Administración → Usuarios**, «Iniciar sesión como» |
| Profesorado | Alumnos activos de **su propio centro** | Solo lectura | **Mis alumnos**, «Ver como este alumno» |

1. El botón llama a `POST /api/auth/impersonate/{user_id}` (`ADMIN` o `TEACHER`). Un alumno de otro centro, un profesor, un administrador o uno mismo devuelven 403; un usuario desactivado, 409.
2. La API devuelve un JWT del usuario con el claim `act` = `{"sub": <id de quien suplanta>}` (RFC 8693) y una validez de 1 hora (`IMPERSONATION_TTL_SECONDS`). La respuesta indica si es de solo lectura (`read_only`). El resto de la API lo trata como el token del usuario: se tienen sus permisos, no los de quien suplanta.
3. **Solo lectura** (la del profesorado): el token lleva además `scope` = `"read"` y la API rechaza con 403 todo método que no sea `GET`, `HEAD` u `OPTIONS` (reservar, cancelar, cambiar el perfil…). Solo admite, además, «Volver a mi sesión» (endpoints marcados con `allowed_read_only`). Un token de un profesor sin ese `scope` no vale. Se ve lo mismo que el alumno, también el enlace de acceso a la máquina de sus reservas (el profesor ya podría verlo cambiándole la contraseña); abrirlo no pasa por la API.
4. La regla se vuelve a comprobar en cada petición: el token deja de valer al caducar, si quien suplanta se desactiva o pierde el rol, si el usuario pasa a ser administrador o, con el profesorado, si el alumno o el profesor cambian de centro, o si el alumno pasa a ser profesor. No se pueden encadenar suplantaciones.
5. Mientras se suplanta, con cualquier alcance, la API rechaza con 403 cambiar la contraseña (`/users/me/password` y `/users/me/force-change-password`) y sincronizarla con IsardVDI (`/users/me/linked-accounts/{provider}/sync`). El email no se puede cambiar desde `/users/me`, y la recuperación de contraseña no usa sesión.
6. La web guarda la suplantación por pestaña (`sessionStorage`), sin tocar el token propio (`localStorage`): las demás pestañas siguen con la sesión propia. Un aviso fijo muestra a quién se suplanta, hasta cuándo y, si es el caso, que es de solo lectura, con «Volver a mi sesión», que llama a `DELETE /api/auth/impersonate` para registrar el fin y revocar el token, y vuelve a la pantalla desde la que se empezó (**Administración → Usuarios** o **Mis alumnos**). Si el token caduca, la pestaña vuelve sola a esa pantalla con la sesión propia. Un 403 de solo lectura se explica en el idioma de la web.
7. Tiempo real: la conexión de eventos de la pestaña suplantada tiene la audiencia del usuario suplantado (`user:<id>` y `users`), nunca la de quien suplanta, y los datos se piden por REST con los permisos del usuario.
8. Auditoría: cada suplantación queda en la base de datos (`backend/app/services/impersonation_history.py`) y en el log de la API.
   - `impersonation_sessions`: una fila al emitir el token, con el email y el rol de quien suplanta y del suplantado tal como eran al empezar (si después se borra la cuenta, el historial conserva el email), el alcance, el inicio, la caducidad y el fin. Su id va en el token como `jti`.
   - `impersonation_requests`: el método, la ruta (sin la query ni el cuerpo) y la hora de cada petición hecha con el token, también las rechazadas por ser de solo lectura. La escribe la validación del token (`get_auth_context`) con su propio commit, así que queda aunque la petición falle después.
   - Un token de suplantación sin fila en el historial (sin `jti`, emitido antes de que existiera, o de otra pareja de usuarios) no vale: ninguna petición suplantada queda fuera. Al desplegar el historial, las suplantaciones en curso vuelven solas a la sesión propia (como al caducar).
   - «Volver a mi sesión» anota el fin (`ended_at`) y revoca el token: desde ese momento la API lo rechaza (401) aunque no haya caducado. Cerrar la pestaña sin volver no deja registro del fin: el token vale hasta que caduca, a la hora, y la pantalla lo muestra como «Sin cierre».
   - La web solo actúa ante un 401 del token que usa la pestaña en ese momento (`handleUnauthorized` en `frontend/src/api/axios.ts`, también para el stream de eventos). Una petición que aún iba con el token suplantado al volver recibe 401 y se ignora, sin cerrar la sesión propia.
   - La administración lo consulta en **Administración → Suplantaciones** (`GET /api/admin/impersonations`, paginado de 50 en 50 y filtrable por el email de cualquiera de las dos partes y por días, en hora de Madrid; las peticiones de cada una, en `GET /api/admin/impersonations/{id}/requests`). Se actualiza con el evento `impersonations.changed`.
   - Retención: `IMPERSONATION_RETENTION_DAYS` (365 por defecto) desde el inicio; `retention-worker` borra cada hora lo más antiguo, con sus peticiones.
   - El log (`docker compose logs api`) sigue registrando con el prefijo `AUDIT` el inicio (`impersonation.start`: id de la suplantación, quién y con qué rol, a quién, el alcance `full` o `read` y hasta cuándo), el fin (`impersonation.stop`) y cada petición (`impersonation.request`, con el método y la ruta).

### Gestión de maquetas

1. Hay una sola pantalla de **Maquetas** (`/mockups`, `MockupsPage.vue`), que se adapta al rol:
   - **Profesorado:** arriba, el bloque «De tu centro» (`TeacherMockupManagement.vue`) con todas las maquetas de su centro, borradores incluidos (`GET /api/mockups/manage`): el estado del gateway de cada una (o «Sin gateway») y cuántos equipos responden, Editar, Gestionar reservas (las franjas), Ver detalles si está publicada y Eliminar, más «+ Nueva maqueta» y el enlace «Gateways del centro» (`/teacher/gateways`, donde se dan de alta y se asignan). Si el centro no tiene maquetas, el bloque lo dice y ofrece «+ Nueva maqueta». Debajo, «Otros centros»: el catálogo (`GET /api/mockups/public`) sin las que ya salen arriba (se quitan por `id`), para no repetirlas.
   - **Alumnado:** el catálogo completo, sin bloques.
   - **Administración:** gestiona las maquetas en su propia pantalla (`/admin/mockups`).
2. Las rutas de crear, editar y franjas siguen en `/teacher/mockups/new`, `/teacher/mockups/:id/edit` y `/teacher/mockups/:id/slots`, y al volver o guardar llevan a Maquetas. La antigua `/teacher/mockups` («Mis maquetas») redirige a `/mockups`, para no romper marcadores; ni ella ni «Gateways» están ya en la navegación del profesorado ni en su panel.
3. Los datos se leen con `useQuery`: el catálogo con `queryKeys.mockupCatalog`, que invalida `mockup.changed`, y las del centro con `queryKeys.managedMockups`, que invalidan además `slots.changed`, `mockup.devices_changed` y `gateway.changed`. El bloque y el filtro de «Otros centros» comparten esta última, así que se piden una sola vez.
4. Las operaciones de escritura se hacen contra `/api/mockups/manage`.
5. La autorización se valida tanto en frontend como en backend.

### Ficheros

1. El frontend sube imágenes o PDFs a `/api/files/upload`.
2. El backend almacena en Garage (S3, bucket privado).
3. Los recursos se sirven desde `/files/...`.
4. El frontend normaliza URLs heredadas para resolverlas siempre contra el origen actual.

### Máquina virtual de la reserva

Si la maqueta tiene plantilla de IsardVDI, cada reserva lleva el estado de su máquina (`vm` en `/reservations/me` y `/reservations/teacher`; `backend/app/services/vm_access.py`). Lo ven el alumno en «Mis reservas» y el profesorado del centro de la maqueta en su listado de reservas (`VmAccess.vue`), con los mismos textos salvo el del botón. La máquina se crea `ISARD_LEAD_MINUTES` antes de la franja, y el acceso se abre a esa hora o, si otro alumno tiene la maqueta justo antes, cuando termina su franja (`backend/app/services/vm_schedule.py`).

| `status` | Cuándo | Lo que se ve |
|---|---|---|
| `scheduled` | Aún no es la hora de crearla | «Máquina disponible a partir de las…» |
| `queued` | Ya es la hora, pero `isard-worker` aún no ha creado el despliegue (lo hace en su siguiente vuelta, cada `ISARD_POLL_INTERVAL_SECONDS`) | «La máquina empezará a prepararse en un momento» |
| `preparing` | El worker la está creando y arrancando (`vm_deployments.status` `PENDING` o `PROVISIONING`) | «Preparando la máquina…» |
| `waiting` | Lista en IsardVDI, pero aún no se ha abierto el acceso | «Máquina lista: acceso a partir de las…» o «Abriendo el acceso a la máquina…» |
| `ready` | Acceso abierto, con `access_url` | Botón «Acceder a la máquina» |
| `failed` | No se pudo preparar (se avisa también por correo) | «No se ha podido preparar la máquina» |
| `ended` | Acceso terminado o reserva anulada | Nada |

`access_from` es la hora a la que se abrirá el acceso y nunca es una hora pasada. En `queued` y `preparing` solo la lleva cuando la maqueta está ocupada justo antes, y el texto la añade («… (acceso a las…)»). `preparing` significa siempre que el worker está en ello: con `isard-worker` parado, la reserva se queda en `queued`. El paso de `scheduled` a `queued` lo marca en la web el temporizador a la hora de `access_from` (ver abajo); con la maqueta ocupada justo antes, esa hora es posterior a la creación: con el worker en marcha, la web pasa directamente a `preparing` con su evento, y si está parado, a `queued` a la hora de acceso. El resto de pasos los marcan los eventos `reservation.changed` que emite el worker.

### Actualización en tiempo real

La API avisa a la web cuando cambia algo que se ve en pantalla, con *Server-Sent Events* en `GET /api/events`. Los eventos solo avisan: llevan un tipo y unos ids (`{"type": "gateway.changed", "gateway_id": "…"}`), nunca datos. La pantalla que lo recibe vuelve a pedir los suyos a su endpoint REST de siempre, así que los permisos siguen en un único sitio y por el stream no viaja nada sensible.

**Bus entre procesos: PostgreSQL `LISTEN/NOTIFY`.** Los cambios los hacen la API, `isard-worker`, `gateway-monitor-worker` y `retention-worker`. Todos publican en el canal `remaket_events`; lo escuchan la API, que se lo pasa a la web, e `isard-worker`, al que despierta (ver «Workers despertados por los eventos» más abajo). Todo el que escucha pasa por `backend/app/event_listener.py` (conexión con `LISTEN`, lectura del mensaje y a quién va). No hay ningún servicio más.

**Hooks del ORM (paquete `backend/app/events/`).** Nadie llama a `emit` a mano: unas reglas declarativas dicen, por modelo, qué columnas importan, qué evento producen, con qué ids y para quién. El mecanismo (`Rule`, `register()`, los hooks, `touch`, `set_origin`) está en `__init__.py`, y las reglas, agrupadas por interesado, un módulo cada uno:

- `screens.py`: lo que ven las pantallas (la audiencia equivale a los permisos);
- `isard_worker.py`: el trabajo de `isard-worker` (`worker:isard`).

Cada módulo declara las suyas con `register(...)`. El paquete los importa todos, y `app.models` importa el paquete, así que cualquier proceso que publique (la API o cualquier worker) tiene todas las reglas. Por eso las reglas de un worker no están en su código (`app/workers/…`): la API tendría que importarlo y, si no lo hiciera, el evento no saldría, sin ningún error. `backend/tests/test_event_rules.py` comprueba que la API y cada worker cargan todas las reglas.

1. `after_flush` anota los objetos creados, borrados o con cambios en esas columnas.
2. `before_commit` hace `flush()`, resuelve las audiencias y publica con `pg_notify` en la misma transacción: si hay *rollback*, no sale nada, y un evento repetido en una transacción sale una vez.

Las sentencias masivas (`insert()`, `update()`, `delete()` de SQLAlchemy Core) no pasan por el ORM. Tras una de ellas, si el cambio se ve, se llama a `events.touch(db, Modelo, "evento", **columnas)` (p. ej. el *upsert* de `password_outbox` en `linked_accounts.queue_password`). También para los estados que se calculan al leer.

**Eventos.**

| Origen | Evento | Audiencia |
|---|---|---|
| `Reservation` (alta, baja, `status`) y `VmDeployment` (`status`, `access_url` presente o ausente, `last_error`) | `reservation.changed` (`reservation_id`) | el alumno y el profesorado del centro de la maqueta |
| `LinkedAccount` y su cola de contraseñas (`password_outbox`) | `linked_account.changed` (`provider`) | el usuario (su perfil) y la administración (la columna «Cuentas vinculadas» de Usuarios) |
| `Gateway`, salvo la telemetría del heartbeat (`GATEWAY_TELEMETRY`), y sus copias de la configuración | `gateway.changed` (`gateway_id`) | la administración y el profesorado de su centro (el de antes y el de después, si cambia) |
| `Mockup` (alta, baja y cualquier columna salvo `updated_at`) y sus textos, imágenes y recursos (`MockupTranslation`, `MockupImage`, `MockupResource`) | `mockup.changed` (`mockup_id`) | la administración y el profesorado del centro de la maqueta |
| `AvailabilitySlot` (alta, baja, anulación) y su ocupación (`Reservation`: alta, baja, `status`) | `slots.changed` (`mockup_id`) | cualquier usuario con sesión (`users`): el calendario de una maqueta lo ve todo el mundo y el evento solo lleva su id |
| `User` (alta, baja, nombre, email, rol, idioma, centro, activo, contraseña provisional) | `user.changed` (`user_id`) | la administración y, si es alumnado, el profesorado de su centro (el de antes y el de después) |
| Catálogo de plantillas de IsardVDI (`IsardCatalogTemplate`, salvo `synced_at`) y cuentas de IsardVDI que se vinculan (`LinkedAccount.external_id`) | `isard_templates.changed` (sin ids: uno por sincronización) | el profesorado del centro del propietario de cada plantilla |
| `MockupDevice` (equipos y `reachable`) y gateway sin conexión o reasignado | `mockup.devices_changed` (`mockup_id`) | la administración (la lista de gateways cuenta los equipos), el profesorado del centro y el alumnado con una reserva en curso de esa maqueta |
| `BackupRun` (cada copia de seguridad que registra el servidor, y las antiguas que se borran) | `backups.changed` (sin ids) | la administración |
| `ImpersonationSession` (inicio, fin y las que borra la retención, con `touch`) e `ImpersonationRequest` (cada petición hecha con un token de suplantación) | `impersonations.changed` (sin ids) | la administración |

Además, lo que es trabajo para `isard-worker` lleva también `worker:isard`: una contraseña nueva en cola, una reserva nueva, anulada o cambiada de franja, la plantilla de una maqueta y un gateway nuevo o reasignado (`mockup_id`, `isard_group_id`, `isard_member_id`). Son reglas propias en `app/events/isard_worker.py`, con el mismo tipo e ids que las de las pantallas, así que en una transacción sale un solo mensaje con la audiencia de todas.

**Heartbeat de los gateways.** Llega cada minuto y no genera un evento por minuto: su telemetría (`last_seen_at`, `uptime_seconds`, `cpu_load`…) no emite, y `gateway_service.record_heartbeat` solo avisa si cambia la insignia visible (conexión, túnel, equipos que responden) o la alcanzabilidad de algún equipo. El paso a *Sin conexión* no lo marca ninguna petición: lo detecta `gateway-monitor-worker` al escribir `alert_offline_since`, y el evento sale solo.

**Audiencias.** Cada evento lleva sus destinatarios como *tokens*: `admin`, `teachers:<centro>`, `user:<id>`, `users` (cualquier sesión; solo para datos que todos pueden ver, como `slots.changed`) y `worker:<nombre>`. Cada conexión tiene los suyos según el usuario (`events.audience_of`) y solo recibe los eventos que comparten alguno. Con suplantación, los del usuario suplantado. Un worker escucha el suyo, y un proceso nunca se avisa a sí mismo: el que declara su token al arrancar (`events.set_origin`) lo quita de lo que publica.

**`GET /api/events`** (`backend/app/routers/events.py` y `backend/app/event_hub.py`):

- Se autentica con la cabecera `Authorization` (el navegador lo lee con `fetch`, no con `EventSource`, que no admite cabeceras): el token no va en la URL ni en los logs.
- Responde `text/event-stream`. Primero `hello` con la versión desplegada (ver «Aviso de nueva versión» más abajo); después, los eventos de su audiencia, cada uno como `data: {…}`, y un comentario `: ping` cada 20 s para que los proxies no corten la conexión.
- `resync` significa «se han podido perder eventos, vuelve a pedirlo todo»: lo recibe un cliente que va lento (su cola de 100 eventos se llena) o todos cuando la API pierde la conexión con PostgreSQL y se reconecta.
- Vive unos 10 minutos (entre 9 y 10, para que no se reconecten todos a la vez), y nunca más allá de la caducidad del token. El cliente se reconecta y se vuelve a autenticar, de modo que una baja, un cambio de rol o de centro, o el fin de una suplantación se aplican solos.
- Autentica, cierra la sesión de la base de datos y después empieza a enviar: una conexión abierta no ocupa el *pool*.
- Como mucho 10 conexiones a la vez por usuario (`429` a partir de ahí); nunca por IP, porque el alumnado de un centro sale por la misma IP pública.
- La API escucha el canal con una sola conexión de PostgreSQL dedicada (psycopg 3 asíncrono) y reparte los eventos a una cola por cliente.
- Al apagar la API (SIGTERM, p. ej. en un despliegue), los streams se cierran solos y los navegadores se reconectan a la nueva; `--timeout-graceful-shutdown 5` acota la espera por el resto de conexiones.

Para probarlo a mano (`-N` desactiva el búfer de curl):

```bash
TOKEN=$(curl -s localhost:3003/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"teacher@remaket.local","password":"ChangeMe123!"}' | jq -r .access_token)
curl -N localhost:3003/api/events -H "Authorization: Bearer $TOKEN"
```

**En el navegador.** Las pantallas leen sus datos con TanStack Query (`@tanstack/vue-query`) y una clave por dato (`['reservations', 'me']`, `['gateway', id, 'backups']`…), y no saben que existe el stream:

- `src/queries/client.ts`: la caché, con `staleTime: Infinity` (los datos solo se vuelven a pedir por un evento), `refetchOnWindowFocus: false` y `retry: false` (un `401` lo gestiona el interceptor de axios).
- `src/queries/keys.ts`: las claves. Son jerárquicas: invalidar `['gateways']` invalida también `['gateways', 'center']`.
- `src/queries/events.ts`: el único fichero que conoce los eventos. Traduce cada uno a los datos que invalida (filtros de TanStack Query: una clave y, si hace falta, un predicado; p. ej. la ficha pública de una maqueta va por `slug` y el evento la encuentra por el `id` de sus datos); `resync` los invalida todos. TanStack Query vuelve a pedir al momento las que hay en pantalla, y las demás al volver a mostrarse.
- `src/composables/useServerEvents.ts`: una conexión por pestaña, abierta desde `App.vue` mientras hay sesión.
  - Se reinicia cuando cambia el token: al iniciar o cerrar sesión y al empezar o terminar de suplantar. La caché es del usuario, así que con otro token se vacía.
  - Si la conexión falla, reconecta con *backoff* (de 1 s a 30 s); cuando la cierra el servidor tras su vida normal, al momento. Si no llega nada en 45 s (ni el `: ping`), la da por muerta.
  - Al reconectar se han podido perder eventos: el `hello` de la conexión nueva se trata como un `resync`.
  - Con un `401`, lo mismo que el resto de la web: vuelve a la sesión propia si se suplantaba, o al login.
  - Una pestaña oculta cierra el stream a los 5 minutos y, al volver a verse, reconecta (y hace `resync`).

**Aviso de nueva versión.** Tras un despliegue, quien tenga la web abierta sigue con el JavaScript anterior contra la API nueva hasta que recarga. Al desplegar, la API se reinicia y los streams se reconectan solos; el `hello` de la conexión nueva trae la versión desplegada y, si no es la del bundle, la web muestra en una esquina «Hay una nueva versión de ReMaKET» con un botón para recargar (`src/components/NewVersionNotice.vue`, `src/composables/useNewVersion.ts`).

- **La versión es el commit** (12 caracteres) con el que se construyeron las imágenes: el build arg `REMAKET_VERSION` de `docker-compose.yml` va a la imagen del backend (`settings.remaket_version`) y al bundle (`VITE_APP_VERSION`, también en `<meta name="remaket-version">` de `index.html`). Es el commit y no el tag para que el mismo código dé siempre la misma versión. La fijan `make up`, `scripts/deploy.sh` y el playbook (ver «Versión desplegada» en `docs/DESPLIEGUE.md`); `/api/health` la muestra.
- **En desarrollo**, `make up` usa el commit con `-dirty` si hay cambios sin commitear, igual en la API y en la web: no avisa sin motivo. Con `npm run dev` el bundle es `dev` y nunca avisa (Vite ya recarga solo). Para probar el aviso: con la web abierta, `make up REMAKET_VERSION=otra` reconstruye las dos imágenes; o solo la API (`docker compose … up -d --build --no-deps api` con `REMAKET_VERSION=otra`), y el aviso sale al reconectar.
- **Es un estado, no un evento:** cada reconexión (cada 10 minutos, al empezar o terminar de suplantar, al volver a una pestaña oculta) trae el mismo `hello` y el aviso no se repite ni se apila. Si se cierra, no vuelve hasta otra versión. Si el servidor vuelve a la del bundle (una vuelta atrás), desaparece. En una pestaña oculta simplemente está ahí al volver; nunca roba el foco ni recarga sola (se perdería lo que se esté escribiendo).
- **Sin bucles:** al recargar se anota la versión en `sessionStorage`. Si tras recargar el bundle sigue siendo otro (una caché intermedia, o una imagen construida sin la otra), no vuelve a avisar por esa versión. `index.html` se sirve con `Cache-Control: no-store`, así que normalmente la recarga trae el bundle nuevo.
- Solo lo ve quien tiene sesión: `GET /api/events` exige autenticación.
- **Pantallas que ya no existen.** Las rutas se cargan bajo demanda, en ficheros con un hash en el nombre. Una pestaña con el bundle anterior que navega a una pantalla que aún no había abierto pide un fichero que el despliegue ha borrado (404) y la navegación falla. El `onError` del router lo reconoce (`isChunkLoadError`) y carga de cero la pantalla a la que se iba, ya con el bundle nuevo: no se pierde nada, porque ya se estaba saliendo de la actual. Como mucho una vez por bundle (`sessionStorage`) y nunca sin red, para no entrar en bucle si el fichero falta de verdad.

**Conectar una pantalla.**

1. Leer los datos con `useQuery({ queryKey: queryKeys.loQueSea, queryFn: funcionDeSrcApi })`, con una clave nueva en `keys.ts` si no existe.
2. En `events.ts`, añadir esa clave a los eventos que la cambian. Si ninguno la cambia, falta un evento en el backend (ver abajo).
3. Tras una acción del usuario, `queryClient.invalidateQueries({ queryKey })` para verla al momento, sin esperar al evento.
4. Un formulario de edición se rellena con la primera respuesta y no se vuelve a pisar con cada aviso: lo que cambie solo (p. ej. el estado de los equipos en la ficha de la maqueta) se lee directamente de los datos de la consulta. Con `gcTime: 0`, al volver a abrirlo se piden datos nuevos. El usuario de la sesión (`useAuth().user`) no es una consulta y, al entrar por la URL o recargar, llega después de montarse la pantalla: nada que dependa de él se decide solo en `onMounted`. Un formulario que parte de él se rellena con `watch(user, …, { immediate: true })` mientras no se haya tocado (`ProfileForms.vue`), y lo que solo se pide para un rol va en `useQuery` con `enabled: isTeacher` o similar (los recursos didácticos de `MockupDetailPage.vue`).
5. Sin temporizadores de refresco. Lo que cambia solo con la hora (p. ej. una reserva que pasa de «se preparará a las…» a «empezará a prepararse» al llegar `access_from`; el paso a «se está preparando» lo marca el evento que emite `isard-worker` al crear la máquina) se resuelve con un único `setTimeout` a esa hora que invalida la clave: `useInvalidateAt(() => horas, clave)` (`src/composables/useInvalidateAt.ts`).
6. En los tests, montar el componente con `createTestQuery()` (`src/test-utils/query.ts`) y simular el evento con `applyServerEvent(query.client, { type: '…', … })`.

**Añadir un evento.**

1. Una regla en el módulo de su interesado (`screens.py` si se ve en una pantalla), dentro de su `register(...)`: modelo, tipo (`<recurso>.changed`), `keys` (las columnas que necesitan los ids y la audiencia), `ids`, `audience` y `columns` (o `ignore`). Un evento sin ids (`ids=lambda _snap: {}`, p. ej. `isard_templates.changed`) sale una vez por transacción. Si el modelo ya tiene una regla con el mismo tipo e ids, en una transacción saldrá una vez.
2. Si el cambio llega por una sentencia masiva o es un estado calculado, `events.touch` donde se produce.
3. Un test en `backend/tests/test_events.py` (con la fixture `published`) que compruebe que sale, a quién y que no sale cuando no debe.
4. Esta tabla, y en `frontend/src/queries/events.ts` las claves que invalida.
5. Si el cambio es trabajo para un worker, una regla con sus columnas y `audience=to(<SU_TOKEN>)` en su módulo (`app/events/<nombre>_worker.py`). Un worker nuevo que escuche es un módulo nuevo: se importa al final de `app/events/__init__.py` y el worker declara `EVENT_TOKEN` (el token con el que escucha y con el que llama a `set_origin`). `test_event_rules.py` falla si un worker escucha un token sin reglas, si hay reglas para un worker que no escucha o si un módulo de reglas no se importa.

**Workers despertados por los eventos.** `isard-worker` da una vuelta cada `ISARD_POLL_INTERVAL_SECONDS` (10 s) y, además, en cuanto llega un mensaje para `worker:isard`. Así, al fijar la contraseña de IsardVDI, el perfil pasa a «Vinculada» en uno o dos segundos. El intervalo queda como red de seguridad por si se perdiera un aviso.

- Qué le despierta no se decide en el worker sino en `app/events/isard_worker.py` (ver arriba): un cambio de pantalla que no es trabajo para él no le llega, y un trabajo que no se ve en ninguna pantalla le llega igual.
- Espera «a un mensaje para él o a que venza el intervalo» con `event_listener.Wakeup`, que vale para cualquier worker. Tras el primer mensaje espera un segundo más: una ráfaga produce una sola vuelta.
- No le avisan sus propios cambios (`events.set_origin(EVENT_TOKEN)`, que es `events.ISARD_WORKER`): si no, cada máquina que avanza le daría otra vuelta.
- Mientras IsardVDI no responde, los eventos no adelantan la vuelta: se respeta la espera creciente entre intentos.
- Solo escucha mientras tiene el bloqueo de líder. Al perderlo cierra la escucha; al recuperarlo, o al reconectar con PostgreSQL, vuelve a escuchar y da una vuelta enseguida, por si se ha perdido algo.
- `gateway-monitor-worker` y `retention-worker` no escuchan: lo que hacen depende de la hora, no de cambios en la base de datos.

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
    queries/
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
- `reservations` — reservas de alumnado. El índice único parcial
  `uq_slot_student_active` sobre `(slot_id, student_id) WHERE status <> 'CANCELLED'`
  evita la doble reserva sin impedir volver a reservar una franja en la que el
  alumno tenía una reserva anulada: la anulada se queda como historial (con su
  motivo) y la nueva es otra fila, con su propia máquina. El servicio bloquea el
  hueco para respetar el aforo.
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
- `backup_runs` — copias de seguridad del servidor que ha registrado
  `scripts/backup.sh` (resultado, snapshot, tamaño, retención y, si falló, el
  final de su salida). Se conservan las 100 últimas. Sin credenciales del
  repositorio: ReMaKET no las conoce.
- `impersonation_sessions` — historial de suplantaciones: quién (id, email y
  rol al empezar) actuó como quién, con qué alcance (`read_only`), inicio,
  caducidad y fin si se volvió a la sesión propia. Los ids pasan a NULL si se
  borra la cuenta; los emails se quedan. Sus peticiones (método, ruta y hora)
  están en `impersonation_requests`, que se borran con ella. Se conservan
  `IMPERSONATION_RETENTION_DAYS` días (`retention-worker`).

El API mantiene los cuatro buckets separados (`materials`, `practices`,
`examples`, `teaching_resources`) aunque compartan tabla: la unificación es
interna. Añadir un nuevo tipo de recurso solo requiere un valor más en el enum
`ResourceKind`, sin nuevas tablas ni migraciones.

## Variables de entorno

### Backend

Variables documentadas en `.env.example`. Los secretos (`JWT_SECRET`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `GARAGE_RPC_SECRET`, `GARAGE_ADMIN_TOKEN`,
`GATEWAY_SECRETS_KEY` e `ISARD_PASSWORD_PUBLIC_KEY`) los genera `make env`
(`scripts/init-env.sh`); los de Garage y S3 son obligatorios y `docker compose`
no arranca sin ellos.

1. `DATABASE_URL` (el backend usa psycopg 3; una URL `postgresql://` se convierte en `postgresql+psycopg://`)
2. `JWT_SECRET`
3. `JWT_ALGORITHM` (`HS256`, `HS384` o `HS512`; otro valor impide arrancar la API)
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
14. `S3_ACCESS_KEY` (obligatoria, sin valor por defecto: `GK` + 24 hex)
15. `S3_SECRET_KEY` (obligatoria, sin valor por defecto: 64 hex)
16. `S3_BUCKET`
17. `S3_REGION`
18. `GARAGE_RPC_SECRET` (obligatoria, sin valor por defecto: 64 hex)
19. `GARAGE_ADMIN_TOKEN` (obligatoria, sin valor por defecto)
20. `GARAGE_CAPACITY`
21. `ISARD_LEAD_MINUTES`, `ISARD_GRACE_MINUTES`, `ISARD_MAX_CONCURRENT_VMS` (calendario y capacidad de las máquinas virtuales)
22. `ISARD_LOGIN_URL`, `ISARD_PASSWORD_PUBLIC_KEY` (cuentas vinculadas del profesorado)
23. `GATEWAY_API_URL`, `GATEWAY_HEARTBEAT_SECONDS`, `GATEWAY_ENROLLMENT_HOURS`, `GATEWAY_PUBLISHED_POOL`, `GATEWAY_PUBLISHED_PREFIX`, `GATEWAY_ISARD_NETWORK`, `GATEWAY_SECRETS_KEY`, `GATEWAY_MONITOR_INTERVAL_SECONDS`, `GATEWAY_BACKUP_MINUTES`, `GATEWAY_BACKUP_KEEP`, `GATEWAY_MANAGEMENT_NETWORKS` (gateways de las maquetas, ver `docs/GATEWAYS.md`)
24. `BACKUP_MAX_AGE_HOURS` (antigüedad máxima de la última copia de seguridad correcta antes de que la pantalla de copias avise)
25. `IMPERSONATION_RETENTION_DAYS` (días que se conserva el historial de suplantaciones; 365 por defecto)

Las credenciales de IsardVDI (`ISARD_ENABLED`, `ISARD_BASE_URL`, `ISARD_USERNAME`,
`ISARD_PASSWORD`, `ISARD_PASSWORD_PRIVATE_KEY`…) no van en `.env` sino en
`isard.env` (ver `isard.env.example`), que solo carga el worker. Las del
repositorio de copias de seguridad, en `backup.env` (lo escribe el playbook),
que solo carga `backup-restic`.

### Frontend local

`frontend/.env.example` define:

1. `VITE_API_URL=/api`

## Dependencias

### Runtime backend

`backend/requirements.txt` contiene solo dependencias necesarias para ejecutar la aplicación.

### Desarrollo backend

`backend/requirements-dev.txt` contiene herramientas auxiliares de prueba y validación.

## Observaciones operativas

1. El correo sale por el relay SMTP de `.env` (Mailpit en desarrollo y staging) desde `backend/app/services/notifications.py`, sin romper el flujo si el envío falla: el fallo queda en el log. Configuración y plazo de envío en «SMTP corporativo» de `docs/DESPLIEGUE.md`.
2. `seed.py` es solo para entornos locales o de demostración.
3. Los recursos subidos se sirven desde el mismo origen para evitar problemas de host, puerto o esquema.
