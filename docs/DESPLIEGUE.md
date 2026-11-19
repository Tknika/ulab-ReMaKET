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
6. `web`

`compose.dev.yml` añade Mailpit y los datos demo para desarrollo y CI. **No se usa en producción.**

## Puertos

### Expuesto por Docker

1. `127.0.0.1:3003 -> web:80`

### No expuestos directamente

1. PostgreSQL
2. Garage (S3)
3. API

## Arranque

```bash
scripts/init-env.sh        # solo la primera vez: crea .env con secretos aleatorios
# revisar .env: WEB_URL, SMTP_*, DEFAULT_* …
sudo ./scripts/deploy.sh
```

`deploy.sh` construye las imágenes, ejecuta `docker compose up -d --wait` (que incluye la inicialización de Garage y las migraciones) y verifica que la aplicación responde a través de nginx. Si algún paso falla, muestra los logs de `storage-init`, `migrate` y `api` y se detiene sin arrancar la API.

Equivalente manual: `docker compose up -d --build --wait`.

No ejecutar `seed.py` en producción: los usuarios demo tienen contraseñas conocidas.

## Nginx del host

Ejemplo mínimo para un dominio único:

```nginx
server {
    listen 80;
    server_name remaket.example.com;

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

El contenedor `web` ya resuelve internamente:

1. `/` hacia la SPA.
2. `/api` hacia FastAPI.
3. `/files` hacia FastAPI para imágenes y PDFs.

## SMTP corporativo

La configuración SMTP queda preparada para una integración futura, por ejemplo con Google Workspace:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=cuenta-corporativa@example.com
SMTP_PASS=credencial-o-app-password
SMTP_FROM=no-reply@example.com
```

Notas:

1. El flujo funcional de envío de correos no está activado todavía.
2. La configuración TLS del dominio público se resuelve en el proxy del host.
3. Cuando se active el envío de correo, habrá que validar la política real del tenant corporativo.

## Actualización de despliegue

```bash
git pull
sudo ./scripts/deploy.sh
```

Las migraciones se aplican automáticamente antes de que arranque la nueva versión de la API.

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

- `GARAGE_ADMIN_TOKEN` debe ser el mismo para `garage` y `storage-init` (ambos lo leen de `.env`).
- `GARAGE_CAPACITY` (por defecto `10G`) solo se usa la primera vez, al crear el layout.
- Si `S3_SECRET_KEY` no coincide con el de la clave ya importada, `storage-init` falla con un mensaje explícito y la API no arranca.

Para ejecutarlo a mano: `docker compose run --rm storage-init`.

La configuración de Garage está en `scripts/garage.toml`.

## Persistencia y backup

Volúmenes persistentes:

1. `postgres-data`
2. `garage-meta` y `garage-data`

Elementos que conviene respaldar:

1. Base de datos PostgreSQL.
2. Objetos almacenados en Garage (volúmenes `garage-meta` y `garage-data`).
3. Fichero `.env` del entorno.

## Seguridad básica

1. Cambiar `JWT_SECRET` en producción.
2. No ejecutar `seed.py` en producción.
3. No exponer directamente PostgreSQL, Garage ni la API.
5. Generar `S3_ACCESS_KEY` (`GK` + 24 hex), `S3_SECRET_KEY` y `GARAGE_RPC_SECRET` (64 hex) propios: `openssl rand -hex 12` / `openssl rand -hex 32`. El bucket es privado; los ficheros solo se sirven a través de la API.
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

Con tráfico bajo basta una copia periódica del bucket: `rclone sync garage:remaket /ruta/backup/remaket`, o una copia de los volúmenes `garage-meta` y `garage-data` con el servicio parado.
