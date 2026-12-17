# Despliegue y operación

## Objetivo de despliegue

La aplicación está preparada para ejecutarse detrás de un Nginx externo que actúa como proxy inverso y termina TLS para un único dominio público.

La API no necesita un subdominio propio: queda accesible bajo `/api` en el mismo dominio.

## Contenedores mínimos

El `docker-compose.yml` estándar usa estos servicios:

1. `postgres`
2. `garage`
3. `storage-init`: se ejecuta una vez en cada arranque y termina. Configura Garage (ver [Inicialización de Garage](#inicialización-de-garage)).
4. `migrate`: se ejecuta una vez en cada arranque y termina. Aplica las migraciones pendientes (`alembic upgrade head`).
5. `api`: solo arranca cuando `storage-init` y `migrate` han terminado bien.
6. `isard-worker`: crea y elimina las máquinas virtuales de las reservas en IsardVDI (ver [Máquinas virtuales](#máquinas-virtuales-isardvdi)). Sin `ISARD_ENABLED=true` queda inactivo.
7. `gateway-monitor-worker`: avisos por correo de los gateways de las maquetas (ver [Gateways](#gateways-de-las-maquetas)).
8. `retention-worker`: cada hora borra el historial de suplantaciones de más de `IMPERSONATION_RETENTION_DAYS` días (365 por defecto). Sin credenciales externas.
9. `web`

Los servicios del perfil `backup` (`backup-files` y `backup-restic`) no arrancan con `up`: los usan los scripts de las [copias de seguridad](#copias-de-seguridad).

`docker-compose.yml` **es el stack de producción** y funciona por sí solo. Los otros dos ficheros no son alternativas a él, sino añadidos que se cargan encima para otros entornos:

| Entorno | Ficheros | Cómo se levanta |
|---|---|---|
| Producción | `docker-compose.yml` | Playbook con `remaket_environment: production` (o `docker compose up` a mano). El correo sale por el relay SMTP de `.env`. |
| Staging (servidor público de pruebas) | `docker-compose.yml` + `compose.staging.yml` | Playbook con `remaket_environment: staging`. Mailpit captura el correo (en `/mail/`, con contraseña) y se cargan los datos demo con contraseñas aleatorias. |
| Desarrollo y CI | `docker-compose.yml` + `compose.dev.yml` | `make up`. Mailpit, datos demo con contraseñas conocidas e IsardVDI simulado. |

El playbook elige los ficheros escribiendo `COMPOSE_FILE` en el `.env` del servidor, así que en cualquier entorno `docker compose …` a mano usa los mismos.

## Puertos

### Expuesto por Docker

1. `127.0.0.1:3003 -> web:80`

### No expuestos directamente

1. PostgreSQL
2. Garage (S3)
3. API

## Arranque

La forma recomendada de instalar y actualizar un servidor es el playbook de Ansible de [`deploy/ansible`](../deploy/ansible/README.md): prepara el sistema (swap, firewall, Docker), el Nginx del host con su certificado de Let's Encrypt y la aplicación, y hace las actualizaciones con copia de seguridad y vuelta atrás automática. Lo que sigue es el proceso manual equivalente.

```bash
scripts/init-env.sh        # solo la primera vez: crea .env con secretos aleatorios
# revisar .env: WEB_URL, SMTP_*, DEFAULT_* …
sudo ./scripts/deploy.sh
```

`deploy.sh` construye las imágenes, ejecuta `docker compose up -d --wait` (que incluye la inicialización de Garage y las migraciones) y verifica que la aplicación responde a través de nginx. Si algún paso falla, muestra los logs de `storage-init`, `migrate`, `api` y los workers y se detiene sin arrancar la API.

Equivalente manual: `REMAKET_VERSION=$(git rev-parse --short=12 HEAD) docker compose up -d --build --wait`.

### Versión desplegada

Las imágenes de la API y de la web se construyen con la misma versión, el commit (12 caracteres), en el build arg `REMAKET_VERSION` de `docker-compose.yml`. La web la compara con la que anuncia la API y, si no coinciden, avisa a quien la tenga abierta de que hay una versión nueva y le ofrece recargar (ver «Aviso de nueva versión» en `docs/APLICACION.md`). `/api/health` la muestra: `{"status":"ok","version":"…"}`.

- La fijan solos el playbook de Ansible, `scripts/deploy.sh` (el commit de la copia de trabajo) y `make up` (el commit, con `-dirty` si hay cambios sin commitear).
- Al construir a mano, pasarla como arriba. Sin ella, las dos imágenes quedan con `dev`: la aplicación funciona igual, pero la web solo avisará de una versión nueva si la anterior se construyó con otra.
- Construir las dos imágenes a la vez (`docker compose build`, sin elegir servicio): una API y una web de versiones distintas mostrarían el aviso a todo el mundo. Aun así, cada pestaña recarga como mucho una vez por versión.

No ejecutar `seed.py` en producción: los usuarios demo tienen contraseñas conocidas.

Las contraseñas demo (`DEFAULT_*_PASSWORD` en `.env`) deben cumplir la misma política que la API (al menos 8 caracteres con mayúscula, minúscula, número y símbolo): si alguna no la cumple, `seed.py` se detiene sin crear nada y dice cuál es. En staging el playbook las genera con el formato `Rk1-` + 24 caracteres hexadecimales, que siempre la cumple.

## Máquinas virtuales (IsardVDI)

Cada reserva de una maqueta con plantilla recibe su propia máquina virtual en IsardVDI, creada a partir de esa plantilla y eliminada al terminar. Lo gestiona el servicio `isard-worker`, el único con credenciales de IsardVDI.

Requiere **IsardVDI v17.81.10 o superior**: en versiones anteriores un Manager podía convertirse en administrador de toda la plataforma.

### Preparación en IsardVDI (una sola vez, la hace un admin de IsardVDI)

1. Una **categoría propia** para ReMaKET (p. ej. `ReMaKET`), separada de las de producción. Su cuota de escritorios simultáneos limita cuántas máquinas puede haber a la vez. Conviene darle una URL de login propia (p. ej. `remaket`, que da `…/login/form/remaket`).
2. Una **cuenta para el worker** en esa categoría con rol **Manager**. Es la única cuenta que configura ReMaKET; no puede actuar fuera de su categoría. Es **de uso exclusivo del worker**: IsardVDI admite una sola sesión por usuario, así que si alguien inicia sesión con ella, invalida la del worker (que vuelve a entrar, pero también expulsa a esa persona). Para administrar a mano, usa una cuenta de administrador de ReMaKET, que también es Manager.

Nada más: **ReMaKET crea y mantiene todo lo demás** dentro de la categoría.

- **Un grupo por centro** y **una cuenta `advanced` por profesor** con centro, cuyo usuario es su email y cuya contraseña es la misma que en ReMaKET. Los administradores de ReMaKET reciben una cuenta **Manager** en el grupo «Administración ReMaKET».
- **Un grupo y un usuario por maqueta**, a cuyo nombre se crean las máquinas de sus reservas, para poder aislar la red de cada maqueta física. El usuario se llama como el slug de la maqueta (el de su URL en ReMaKET, p. ej. `maqueta-demo-plc`); si ese nombre ya lo usa otra persona en la categoría, se añade un sufijo (`-2`).
- Los cambios en ReMaKET se trasladan solos: renombrar un centro o una maqueta, cambiar a alguien de centro o de rol, o cambiar su email (se crea una cuenta nueva y se le traspasan las plantillas).
- Las **bajas** no borran nada: la cuenta se desactiva y sus plantillas pasan a la cuenta del worker, para que las maquetas que las usan sigan funcionando. Un administrador puede reasignarlas a otro profesor desde IsardVDI.
- El alumnado **no** tiene cuenta en IsardVDI: entra por el enlace directo de su máquina.

El profesorado crea sus plantillas en IsardVDI con su cuenta; **no hace falta compartirlas**. En menos de un minuto aparecen en el selector de la maqueta para el profesorado de su centro.

### Plantillas base

Un profesor recién creado no tiene nada de lo que partir: necesita un sistema operativo base para crear su escritorio, instalar el software de la maqueta y convertirlo en la plantilla de la maqueta. Un **administrador de IsardVDI** las deja preparadas una vez (las descargas del repositorio de IsardVDI solo están a su alcance; el worker, que es Manager de su categoría, no puede):

```bash
scripts/isard-base-templates.sh --list                                # descargas disponibles
scripts/isard-base-templates.sh "Ubuntu Desktop 26.04 LTS - GNOME"    # por defecto si no se indica
scripts/isard-base-templates.sh "IsardVDI test desktop"               # ligera, para pruebas
```

El script (`backend/isard_base_templates.py`, dentro del contenedor de `isard-worker`) descarga el escritorio si hace falta, lo convierte en una plantilla con el mismo nombre y la comparte con la categoría de ReMaKET sin quitar lo que ya tuviera compartido. Pide la contraseña del administrador (o la lee de `ISARD_ADMIN_PASSWORD`) y no la guarda. Se puede repetir sin efectos. Si la instalación de IsardVDI ya tiene plantillas base, basta con compartirlas con la categoría de ReMaKET desde su panel.

Estas plantillas no aparecen en el selector de las maquetas (no son de ningún profesor): sirven de punto de partida.

### Contraseñas

ReMaKET no guarda contraseñas en claro. Cuando las ve (alta, cambio, restablecimiento o primer inicio de sesión de quien aún no está vinculado), la API las cifra con una **clave pública** y las deja en la base de datos; solo el worker tiene la **clave privada** para descifrarlas y aplicarlas en IsardVDI. Así la API sigue sin poder actuar sobre IsardVDI.

En el perfil, cada profesor ve el estado de su cuenta de IsardVDI, el enlace a la página de login y un botón «Sincronizar», que pide su contraseña de ReMaKET, por si algo quedó pendiente.

### Configuración

`make env` (o `scripts/init-env.sh`) genera el par de claves: la pública en `.env` (`ISARD_PASSWORD_PUBLIC_KEY`) y la privada en `isard.env` (`ISARD_PASSWORD_PRIVATE_KEY`). `isard.env` **solo lo carga el worker**: la API lee de la base de datos lo que el worker deja (catálogo, estado de las cuentas), así que comprometerla no da control sobre IsardVDI.

```bash
scripts/init-env.sh        # .env + isard.env, con el par de claves
# en isard.env: ISARD_BASE_URL, ISARD_USERNAME/ISARD_PASSWORD (cuenta Manager),
#               ISARD_CATEGORY_ID (id de la categoría) y ISARD_ENABLED=true
# en .env:      ISARD_LOGIN_URL (página de login de la categoría)
sudo ./scripts/deploy.sh
```

En `.env` quedan también los valores no secretos que usan la API y el worker: `ISARD_LEAD_MINUTES`, `ISARD_GRACE_MINUTES` e `ISARD_MAX_CONCURRENT_VMS`. Este último debe coincidir con la cuota de la categoría: al reservar se rechaza (409) una reserva que haría superarlo en algún momento.

Si se regenera el par de claves, las contraseñas que estuvieran en cola no se podrán aplicar: esas cuentas aparecerán con error en el perfil y se arreglan con «Sincronizar» o al volver a iniciar sesión.

### Calendario de cada máquina

La maqueta física la usa un alumno cada vez:

- La máquina se crea y arranca `ISARD_LEAD_MINUTES` antes de la franja.
- El alumno recibe el enlace y puede entrar desde ese momento si la maqueta está libre; si otro alumno la tiene reservada justo antes, cuando termina esa franja.
- Al terminar, conserva el acceso `ISARD_GRACE_MINUTES` si nadie más la ha reservado; si no, hasta que empieza la siguiente franja.
- Al cortar el acceso, la máquina se **oculta**, que es lo que invalida el enlace (visible, el enlace la volvería a arrancar aunque estuviese parada); después se para y se elimina, también de la papelera de IsardVDI.

### Acceso del alumno

Cuando se abre el acceso, el alumno recibe el enlace por correo y lo tiene además en **«Mis reservas»**, con un botón «Acceder a la máquina» junto a «Cancelar reserva»; antes de esa hora la reserva muestra en qué punto está la máquina (pendiente, a punto de prepararse, preparándose o lista) y desde cuándo podrá entrar (estados en `docs/APLICACION.md`). El profesorado del centro de la maqueta ve el mismo botón en la pestaña «Del centro» de Reservas, para poder ayudar al alumno. El enlace solo se guarda mientras dura el acceso y deja de mostrarse (y de funcionar) al cortarlo.

### Fallos y avisos

- Si una máquina no se puede preparar, se avisa por correo al alumno, al profesorado del centro de la maqueta y a los administradores (estos últimos con el detalle técnico).
- Si IsardVDI no responde o rechaza las credenciales, el worker espera cada vez más entre intentos y, si la incidencia dura más de `ISARD_OUTAGE_ALERT_MINUTES`, avisa a los administradores (y de nuevo cuando se recupera).
- Cada `ISARD_SWEEP_INTERVAL_SECONDS` el worker elimina las máquinas `remaket-*` que ninguna reserva reclama (p. ej. tras restaurar una copia de la base de datos).
- Cada `ISARD_DIRECTORY_INTERVAL_SECONDS` el worker repasa grupos y cuentas y corrige cualquier diferencia con ReMaKET (por ejemplo, una cuenta borrada a mano en IsardVDI, que se recrea con la siguiente contraseña).
- Solo trabaja un worker a la vez (bloqueo de PostgreSQL): uno lanzado por error queda en espera.

```bash
sudo docker compose logs -f isard-worker
```

## Gateways de las maquetas

Los gateways (MikroTik) de las maquetas remotas llaman a la API (`/api/gateways/*`) por HTTPS: no hace falta abrir ningún puerto nuevo, pero `WEB_URL` (o `GATEWAY_API_URL`, si los gateways deben usar otra URL) tiene que ser accesible desde la red de los centros y con un certificado que RouterOS reconozca (Let's Encrypt sirve). El alta y el funcionamiento están en `docs/GATEWAYS.md`. Los avisos por correo de los gateways los envía el servicio `gateway-monitor-worker` (sin más credenciales que la base de datos y el SMTP; `GATEWAY_MONITOR_INTERVAL_SECONDS`). Las copias de la configuración de los gateways se guardan en PostgreSQL (`GATEWAY_BACKUP_MINUTES`, `GATEWAY_BACKUP_KEEP`), así que entran en las copias de la base de datos: `sudo docker compose logs -f gateway-monitor-worker`.

`GATEWAY_SECRETS_KEY` cifra los secretos de los gateways (la configuración WireGuard de su Remote VPN). `make env` la genera en instalaciones nuevas, y en una existente la añade `scripts/init-env.sh --update` (lo ejecuta el playbook en cada despliegue; a mano, después de actualizar el código y antes de arrancar). Nunca se regenera si ya existe.

Inclúyela en las copias de seguridad de los secretos: sin ella no se pueden descifrar las configuraciones guardadas (habría que volver a subir el `.conf` de cada gateway y rotar sus contraseñas de `admin`). `GATEWAY_PUBLISHED_POOL` debe quedar dentro de `WG_MAIN_NET` de IsardVDI y fuera de sus redes de usuarios, hipervisores y escritorios (con la configuración por defecto de IsardVDI, `10.3.0.0/16`), y `GATEWAY_ISARD_NETWORK` debe ser el `WG_MAIN_NET` de IsardVDI (`10.0.0.0/14` por defecto): las redes locales de las maquetas no pueden solaparse con él.

## Nginx del host

Ejemplo mínimo para un dominio único, con TLS y HTTP/2 (el playbook de Ansible deja una configuración equivalente, ver [`deploy/ansible/README.md`](../deploy/ansible/README.md#nginx-del-host)). `http2 on;` necesita Nginx 1.25.1 o posterior: la versión de los repositorios de algunas distribuciones (1.24 en Ubuntu 24.04) es anterior, así que conviene el [paquete de nginx.org](https://nginx.org/en/linux_packages.html), rama *stable*. Con una versión anterior, quitar `http2 on;` (el sitio funciona igual, en HTTP/1.1).

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name remaket.example.com;

    location /.well-known/acme-challenge/ {
        root /var/www/letsencrypt;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name remaket.example.com;

    ssl_certificate /etc/letsencrypt/live/remaket.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/remaket.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    client_max_body_size 60m;  # algo más que MAX_UPLOAD_SIZE_MB (50 por defecto)

    # Eventos en tiempo real (Server-Sent Events): sin búfer y con conexiones largas.
    location = /api/events {
        proxy_pass http://127.0.0.1:3003;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 15m;
        gzip off;
    }

    location / {
        proxy_pass http://127.0.0.1:3003;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

El bloque `location = /api/events` es para las actualizaciones en tiempo real (*Server-Sent Events*, ver `docs/APLICACION.md`): sin él, Nginx acumula los eventos en su búfer y la web no los recibe hasta mucho después. El contenedor `web` ya lo hace con su propio Nginx, pero Nginx no reenvía la cabecera `X-Accel-Buffering` que pone la API, así que el proxy del host también lo necesita. Para comprobarlo, con un token de sesión: `curl -N https://remaket.example.com/api/events -H "Authorization: Bearer $TOKEN"` debe mostrar `data: {"type": "hello", …}` al momento y `: ping` cada 20 s. Al recargar Nginx, los procesos antiguos cortan los streams que sigan abiertos a los 10 s (`worker_shutdown_timeout`, en el `nginx.conf` del playbook) y los navegadores se reconectan.

HTTP/2 solo se usa con TLS. Para comprobarlo: `curl --http2 -sI https://remaket.example.com/ | head -1` debe empezar por `HTTP/2`. Entre el Nginx del host y el contenedor `web` todo va en HTTP/1.1 (`proxy_http_version 1.1`), y no hace falta más.

El contenedor `web` limita las peticiones de los gateways por IP. Para ello toma la IP real de la cabecera `X-Real-IP` cuando la petición llega desde una red privada, así que el proxy del host debe ponerla, como en el ejemplo. `GATEWAY_MANAGEMENT_NETWORKS` (vacía por defecto) indica desde qué redes de los centros se puede administrar un gateway; sin ella, solo desde la LAN de su maqueta (ver `docs/GATEWAYS.md`).

El contenedor `web` ya resuelve internamente:

1. `/` hacia la SPA.
2. `/api` hacia FastAPI.
3. `/files` hacia FastAPI para imágenes y PDFs.

## SMTP corporativo

En producción el correo sale por el relay SMTP de `.env`, por ejemplo con Google Workspace:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=cuenta-corporativa@example.com
SMTP_PASS=credencial-o-app-password
SMTP_FROM=no-reply@example.com
SMTP_TIMEOUT_SECONDS=10
```

Notas:

1. En el puerto 587 se negocia STARTTLS; en cualquier otro puerto la conexión va sin cifrar (es lo que usa Mailpit en desarrollo y staging). SMTPS (puerto 465) no está soportado.
2. El correo se envía de forma síncrona: desde la API (confirmación y cancelación de reservas…) dentro de la propia petición, salvo el de restablecimiento de contraseña, que se envía justo después de responder para que ni lo que tarda ni un fallo del envío revelen si el correo está registrado (`/auth/forgot-password` responde siempre 204), y desde `isard-worker` (enlace de acceso a la máquina, avisos de fallo) y `gateway-monitor-worker` (avisos de los gateways) dentro de su ciclo. `SMTP_TIMEOUT_SECONDS` (por defecto 10) es el plazo de cada envío completo, de la conexión al final del mensaje, STARTTLS y autenticación incluidos: si el relay no responde (un firewall que descarta la salida, como hace Hetzner por defecto con los puertos 25 y 465, o un relay saturado), el envío falla al vencer y queda en el log del servicio, y la petición responde y el worker sigue con su ciclo. El correo del enlace de la máquina se reintenta en los ciclos siguientes.
3. La configuración TLS del dominio público se resuelve en el proxy del host.
4. Hay que validar la política real del tenant corporativo (cuenta de envío, límites diarios, SPF/DKIM del dominio de `SMTP_FROM`).

## Actualización de despliegue

Con Ansible, cambiar `remaket_version` en el inventario (un tag de release) y ejecutar `ansible-playbook site.yml --tags remaket`. El playbook construye la versión nueva con la anterior en marcha, completa `.env` con las claves y secretos nuevos, para todo menos PostgreSQL, copia la base de datos, aplica las migraciones y comprueba que la API responde; si algo falla, vuelve a la versión anterior y restaura la copia. Detalles en [`deploy/ansible/README.md`](../deploy/ansible/README.md#actualizar).

A mano, el equivalente es:

```bash
git fetch --tags && git checkout --detach v1.2.0      # la versión nueva
scripts/init-env.sh --update                          # claves y secretos nuevos de .env.example
export REMAKET_VERSION=$(git rev-parse --short=12 HEAD)
sudo -E docker compose build --pull                   # con la anterior en marcha
sudo docker compose stop $(sudo docker compose config --services | grep -vx postgres)
sudo docker compose exec -T postgres pg_dump -U postgres --format=custom remaket > /opt/remaket-backups/antes-de-v1.2.0.dump
sudo ./scripts/deploy.sh                              # migraciones + arranque + verificación
```

Las migraciones se aplican automáticamente (servicio `migrate`) antes de que arranque la nueva versión de la API. Para volver atrás: `git checkout` de la versión anterior, recrear la base de datos (`dropdb`/`createdb`), `pg_restore` de la copia y `deploy.sh`.

## Logs y comprobaciones

```bash
docker compose logs -f web
docker compose logs -f api
docker compose ps
```

Endpoints útiles:

1. `http://localhost:3003/api/health`
2. `http://localhost:3003/api/docs`

## Inicialización de Garage

Garage no se configura por variables de entorno: hay que asignar el layout, importar la clave S3 de `.env`, crear el bucket y dar permisos a la clave. Lo hace el servicio `storage-init` (`backend/init_storage.py`) en cada arranque, mediante la API de administración de Garage. Es idempotente: lo que ya existe se deja como está, también en instalaciones inicializadas antes a mano.

- Sus secretos son obligatorios y no tienen valor por defecto: `GARAGE_RPC_SECRET` (64 hex; con otro formato Garage no arranca), `GARAGE_ADMIN_TOKEN` (64 hex), `S3_ACCESS_KEY` (`GK` + 24 hex) y `S3_SECRET_KEY` (64 hex). Los genera `scripts/init-env.sh` (`make env`), y `--update` rellena los que estén vacíos. Si falta alguno o está vacío, cualquier `docker compose` se detiene antes de arrancar nada con `Falta <VARIABLE> en .env …`. A mano: `echo GK$(openssl rand -hex 12)` para la clave y `openssl rand -hex 32` para los demás.
- `GARAGE_ADMIN_TOKEN` debe ser el mismo para `garage` y `storage-init` (ambos lo leen de `.env`).
- `GARAGE_CAPACITY` (por defecto `10G`) solo se usa la primera vez, al crear el layout.
- Si `S3_SECRET_KEY` no coincide con el de la clave ya importada, `storage-init` falla con un mensaje explícito y la API no arranca.

Para ejecutarlo a mano: `docker compose run --rm storage-init`.

La configuración de Garage está en `scripts/garage.toml`.

## Persistencia y copias de seguridad

Volúmenes persistentes:

1. `postgres-data`
2. `garage-meta` y `garage-data`

Además, `.env` e `isard.env` guardan secretos que se generan en el servidor y no existen en ningún otro sitio (`JWT_SECRET`, `GATEWAY_SECRETS_KEY`, el par de claves de las contraseñas de IsardVDI…). Sin `GATEWAY_SECRETS_KEY` no se pueden descifrar los secretos de los gateways guardados en la base de datos; sin la clave privada del worker, las contraseñas en cola para IsardVDI.

El `pg_dump` que hace el playbook antes de cada actualización (`/opt/remaket-backups/`) sirve para volver atrás si la actualización falla, no para recuperarse de un desastre: solo es de la base de datos y se queda en el propio servidor.

### Copias de seguridad

Las copias son **del servidor, no de la aplicación**: las configura el playbook de Ansible (rol `backup`) y las hace `scripts/backup.sh` desde un temporizador de systemd (`remaket-backup.timer`, cada noche). ReMaKET no conoce el repositorio ni sus credenciales: solo registra el resultado de cada copia, lo enseña a la administración en **Administración → Copias de seguridad** y le avisa por correo cuando una falla (y cuando vuelven a funcionar). La restauración tampoco pasa por ReMaKET: es el playbook `restore.yml` sobre un servidor limpio, así que no depende de que la aplicación funcione.

Cada copia, sin parar el servicio:

| Qué | Cómo |
|---|---|
| Base de datos | `pg_dump --format=custom` (consistente en caliente) |
| Ficheros subidos | el bucket de Garage por su API S3 (`rclone sync`, servicio `backup-files`), con las mismas claves que la API |
| Configuración y secretos | `.env` e `isard.env` |
| Versión desplegada | `VERSION` (commit) y la etiqueta `version=` del snapshot |

Todo se deja en `/var/backups/remaket` (que se conserva, para que la siguiente copia sea incremental) y [restic](https://restic.net/) lo sube **cifrado y deduplicado** a un repositorio externo (servicio `backup-restic`): las copias diarias de lo que no cambia apenas ocupan. Después aplica la retención (por defecto 7 diarias, 4 semanales y 6 mensuales) y registra la copia en ReMaKET (`python -m app.cli.backup_report` en el contenedor de la API).

rclone y restic van en contenedores del perfil `backup` de `docker-compose.yml` (no arrancan con `up`), con la versión fijada como el resto de imágenes. Solo `backup-restic` carga `backup.env` (repositorio, contraseña y credenciales), que escribe el playbook con permisos `0600`.

Configuración en el inventario (los secretos, con `ansible-vault`; todas las variables en `deploy/ansible/roles/backup/defaults/main.yml`):

```yaml
backup_repository: s3:https://s3.example.org/remaket-backups
backup_password: "{{ vault_backup_password }}"
backup_env:
  AWS_ACCESS_KEY_ID: "{{ vault_backup_access_key }}"
  AWS_SECRET_ACCESS_KEY: "{{ vault_backup_secret_key }}"
```

Sin `backup_repository`, el playbook avisa de que el servidor no tiene copias. El repositorio debe estar **fuera del proveedor del servidor** (un bucket S3 de otro proveedor, un rest-server, un SFTP con `backup_ssh_private_key`…), y la contraseña de restic custodiada además fuera del servidor y del inventario: sin ella las copias son irrecuperables. El primer `backup.sh` inicializa el repositorio; uno que no responde o una contraseña equivocada hacen fallar la copia (nunca crean otro).

Operación:

```bash
sudo systemctl start remaket-backup          # una copia ahora
systemctl list-timers remaket-backup.timer   # la próxima
journalctl -u remaket-backup                 # el detalle de cada copia
cd /opt/remaket && sudo docker compose --profile backup run --rm backup-restic snapshots   # copias del repositorio
```

La pantalla de copias avisa si la última correcta tiene más de `BACKUP_MAX_AGE_HOURS` horas (26, para una copia diaria con su retraso aleatorio), también si el temporizador ha dejado de ejecutarse. Antes de parar los servicios, una actualización con el playbook espera a que termine la copia en marcha; una copia que empiece durante la actualización (servicios parados) falla y se avisa, y la siguiente va bien.

### Restaurar

Tras un desastre, en un servidor nuevo con el mismo inventario (mismo `remaket_domain`, o `backup_host` apuntando al servidor perdido) y la misma `remaket_version` que la copia, o posterior:

```bash
ansible-playbook site.yml restore.yml -e restore_confirm=true
```

`site.yml` instala ReMaKET vacío, sin arrancar `isard-worker` ni `gateway-monitor-worker` (con `restore_confirm`, `remaket_stopped_services` los deja parados: con la base de datos vacía, `isard-worker` borraría en IsardVDI los grupos de las maquetas y los gateways), y `restore.yml` (`scripts/restore.sh`) le pone encima la última copia:

1. Busca la copia y comprueba que su versión no es posterior a la desplegada (las migraciones solo van hacia delante; si lo es, pide desplegar esa versión).
2. La descarga (`restic restore`) en `/var/backups/remaket-restore`.
3. Para todo menos PostgreSQL y Garage.
4. Restaura `.env` e `isard.env` de la copia, salvo `GARAGE_RPC_SECRET`, `GARAGE_ADMIN_TOKEN`, `S3_ACCESS_KEY` y `S3_SECRET_KEY`, que son de este Garage y no de los datos. Los anteriores quedan en `before-restore.env` e `isard.before-restore.env`.
5. Recrea la base de datos y carga la copia (`pg_restore`).
6. Deja el bucket de Garage igual que en la copia (`rclone sync`).
7. Arranca (`migrate` aplica las migraciones que falten); el playbook vuelve a aplicar los valores del inventario (dominio, SMTP, IsardVDI…) y comprueba que la API responde.

En un servidor de 2 vCPU y 4 GB, las dos cosas juntas tardan unos 4 minutos, casi todos en construir las imágenes; la restauración en sí, menos de un minuto con una base de datos pequeña (crece con la base de datos y el bucket, sobre todo por la descarga).

Como se restauran `JWT_SECRET` y la clave de los gateways, las sesiones abiertas siguen valiendo y los gateways siguen conectando sin repetir el alta. Otras opciones: `-e restore_snapshot=<id>` (una copia concreta, de `restic snapshots`), `-e restore_from_host=<nombre>` (las copias de otro servidor). Sin Ansible: `sudo scripts/restore.sh --yes` en `/opt/remaket`, con `backup.env` en su sitio.

**Probar la restauración** (conviene hacerlo de vez en cuando) en un servidor temporal, con `remaket_environment: staging` (Mailpit captura todo el correo), `backup_timer_enabled: false` (que no escriba en el repositorio) y `-e restore_isolated=true`: no arrancan `isard-worker` ni `gateway-monitor-worker` e `ISARD_ENABLED=false`, para que el servidor restaurado no cree ni borre máquinas en IsardVDI ni avise a nadie de los gateways. El servidor de prueba se elimina al acabar.

En local, contra el stack de desarrollo, sirve un rest-server en su red y `backup.env` con `RESTIC_REPOSITORY='rest:http://rest:8000/remaket'` y `RESTIC_PASSWORD`:

```bash
docker run -d --rm --network remaket-dev_default --name rest -e OPTIONS=--no-auth restic/rest-server:0.14.0
export BACKUP_COMPOSE="docker compose -p remaket-dev -f docker-compose.yml -f compose.dev.yml"
export BACKUP_DIR=$PWD/.backup BACKUP_RESTORE_DIR=$PWD/.backup-restore
scripts/backup.sh && scripts/restore.sh --yes    # restaurar un stack de desarrollo tarda unos 20 s
```

## Seguridad básica

1. Cambiar `JWT_SECRET` en producción.
2. No ejecutar `seed.py` en producción.
3. No exponer directamente PostgreSQL, Garage ni la API.
5. Los secretos de Garage y S3 no tienen valores por defecto: generarlos con `scripts/init-env.sh` (ver «Inicialización de Garage»), nunca copiarlos de otra instalación. El bucket es privado; los ficheros solo se sirven a través de la API.
4. Mantener el puerto `3003` ligado a localhost cuando el proxy se ejecute en el host.

## Migración desde MinIO a Garage

Las rutas de objeto (`images/...`, `docs/...`) no cambian, por lo que la base de datos no se toca.

1. Actualizar `.env`: sustituir las variables `MINIO_*` por `S3_*`, `GARAGE_RPC_SECRET`, etc. (ver `.env.example`).
2. Inicializar Garage (ver sección anterior o ejecutar `scripts/deploy.sh`). Con el MinIO antiguo aún disponible (por ejemplo en un compose temporal con el volumen `minio-data` y el puerto 9000 expuesto), levantar Garage: `docker compose up -d garage`.
3. Copiar los objetos con rclone (remotos `minio` y `garage` de tipo S3; Garage en `region = garage`, `force_path_style = true`):
   `rclone sync minio:remaket garage:remaket --checksum`
4. Verificar: `rclone check minio:remaket garage:remaket` y comparar el recuento de objetos.
5. Arrancar el stack completo (`docker compose up -d --build`) y comprobar una descarga existente.
6. Conservar el volumen `minio-data` unos días como respaldo y después eliminarlo (`docker volume rm`).

## Backup de Garage

Los ficheros de Garage entran en las copias de seguridad del servidor, copiados por su API S3 (ver [Copias de seguridad](#copias-de-seguridad)). No se copian los volúmenes `garage-meta` y `garage-data` en marcha: la copia no sería consistente.
