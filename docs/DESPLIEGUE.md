# Despliegue y operación

## Objetivo de despliegue

La aplicación está preparada para ejecutarse detrás de un Nginx externo que actúa como proxy inverso y termina TLS para un único dominio público.

La API no necesita un subdominio propio: queda accesible bajo `/api` en el mismo dominio.

## Contenedores mínimos

El `docker-compose.yml` estándar usa estos servicios:

1. `postgres`
2. `minio`
3. `api`
4. `web`

## Puertos

### Expuesto por Docker

1. `127.0.0.1:3003 -> web:80`

### No expuestos directamente

1. PostgreSQL
2. MinIO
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

## Persistencia y backup

Volúmenes persistentes:

1. `postgres-data`
2. `minio-data`

Elementos que conviene respaldar:

1. Base de datos PostgreSQL.
2. Objetos almacenados en MinIO.
3. Fichero `.env` del entorno.

## Seguridad básica

1. Cambiar `JWT_SECRET` en producción.
2. No ejecutar `seed.py` en producción.
3. No exponer directamente PostgreSQL, MinIO ni la API.
4. Mantener el puerto `3003` ligado a localhost cuando el proxy se ejecute en el host.
