# Despliegue y operación

## Objetivo de despliegue

La aplicación está preparada para ejecutarse detrás de un Nginx externo que actúa como proxy inverso y termina TLS para un único dominio público.

La API no necesita un subdominio propio: queda accesible bajo `/api` en el mismo dominio.

## Contenedores mínimos

El `docker-compose.yml` estándar usa estos servicios:

1. `postgres`
2. `garage`
3. `api`
4. `web`

## Puertos

### Expuesto por Docker

1. `127.0.0.1:3003 -> web:80`

### No expuestos directamente

1. PostgreSQL
2. Garage (S3)
3. API

## Arranque

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api alembic upgrade head
docker compose exec api python seed.py
```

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
docker compose up -d --build
docker compose exec api alembic upgrade head
```

## Logs y comprobaciones

```bash
docker compose logs -f web
docker compose logs -f api
docker compose ps
```

Endpoints útiles:

1. `http://localhost:3003/api/health`
2. `http://localhost:3003/api/docs`

## Inicialización de Garage (una sola vez)

Garage no se configura por variables de entorno: tras el primer arranque hay que asignar el layout, importar la clave S3 de `.env` y crear el bucket. `scripts/deploy.sh` lo hace automáticamente (es idempotente). Para un despliegue manual, con el servicio `garage` en marcha (`docker compose up -d garage`):

```bash
G="docker compose exec -T garage /garage"
$G layout assign -z dc1 -c 10G "$($G node id -q | cut -d@ -f1)"
$G layout apply --version 1
$G key import --yes -n remaket-app "$S3_ACCESS_KEY" "$S3_SECRET_KEY"
$G bucket create remaket
$G bucket allow --read --write --owner remaket --key "$S3_ACCESS_KEY"
```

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
