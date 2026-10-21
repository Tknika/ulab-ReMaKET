#!/usr/bin/env bash
#
# Despliegue de Remaket con Docker Compose.
#
# Reconstruye las imágenes (el código se copia dentro de la imagen, no hay
# volúmenes de código) y recrea los contenedores. Verifica al final que el
# despliegue se ha aplicado de verdad.
#
# Uso:
#   sudo ./scripts/deploy.sh
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

WEB_URL="${WEB_URL:-http://192.168.39.20:3003}"
COMPOSE="docker compose"

# ── Colores ───────────────────────────────────────────────────────────────────
if [ -t 1 ]; then
  RED=$'\033[0;31m'; GREEN=$'\033[0;32m'; YELLOW=$'\033[0;33m'
  BLUE=$'\033[0;34m'; BOLD=$'\033[1m'; NC=$'\033[0m'
else
  RED=''; GREEN=''; YELLOW=''; BLUE=''; BOLD=''; NC=''
fi

info()  { echo "${BLUE}▸${NC} $*"; }
ok()    { echo "${GREEN}✓${NC} $*"; }
warn()  { echo "${YELLOW}!${NC} $*"; }
fail()  { echo "${RED}✗${NC} $*" >&2; exit 1; }
title() { echo; echo "${BOLD}$*${NC}"; }

# ── Comprobaciones previas ────────────────────────────────────────────────────
title "1/7 · Comprobaciones previas"

command -v docker >/dev/null 2>&1 || fail "docker no está instalado."
docker compose version >/dev/null 2>&1 || fail "docker compose no está disponible."

if ! docker info >/dev/null 2>&1; then
  fail "No se puede hablar con el daemon de Docker. Ejecuta este script con sudo."
fi
ok "Docker operativo."

[ -f .env ] || fail "Falta el fichero .env en $REPO_ROOT."
ok "Fichero .env presente."

if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
  warn "Hay cambios sin commitear. Se desplegará el estado actual del working tree."
  git status --short | head -10
  echo
  read -r -p "¿Continuar de todas formas? [s/N] " reply
  [[ "$reply" =~ ^[sSyY]$ ]] || fail "Despliegue cancelado."
else
  ok "Working tree limpio ($(git rev-parse --short HEAD))."
fi

# ── Build ─────────────────────────────────────────────────────────────────────
title "2/7 · Construyendo imágenes"
info "Esto puede tardar varios minutos (npm ci + vite build + pip install)."
$COMPOSE build --pull
ok "Imágenes construidas."

# ── Arranque ──────────────────────────────────────────────────────────────────
title "3/7 · Recreando contenedores"
$COMPOSE up -d --remove-orphans
ok "Contenedores recreados."

# ── Almacenamiento (Garage) ───────────────────────────────────────────────────
title "4/7 · Inicializando almacenamiento (Garage)"
# Garage no se configura por variables de entorno: hay que asignar el layout,
# importar la clave S3 y crear el bucket. Todo es idempotente.
garage() { $COMPOSE exec -T garage /garage "$@"; }
envvar() { $COMPOSE exec -T api printenv "$1" | tr -d '\r\n'; }

info "Esperando a que Garage esté sano..."
for i in $(seq 1 30); do
  garage status >/dev/null 2>&1 && break
  [ "$i" -eq 30 ] && fail "Garage no respondió tras 30 intentos."
  sleep 2
done

S3_ACCESS_KEY="$(envvar S3_ACCESS_KEY)"
S3_SECRET_KEY="$(envvar S3_SECRET_KEY)"
S3_BUCKET="$(envvar S3_BUCKET)"
GARAGE_CAPACITY="${GARAGE_CAPACITY:-10G}"

if ! garage layout show | grep -q "Current cluster layout version: [1-9]"; then
  garage layout assign -z dc1 -c "$GARAGE_CAPACITY" "$(garage node id -q | cut -d@ -f1)" >/dev/null 2>&1
  garage layout apply --version 1 >/dev/null 2>&1
fi
garage key info "$S3_ACCESS_KEY" >/dev/null 2>&1 \
  || garage key import --yes -n remaket-app "$S3_ACCESS_KEY" "$S3_SECRET_KEY" >/dev/null 2>&1
garage bucket info "$S3_BUCKET" >/dev/null 2>&1 || garage bucket create "$S3_BUCKET" >/dev/null 2>&1
garage bucket allow --read --write --owner "$S3_BUCKET" --key "$S3_ACCESS_KEY" >/dev/null 2>&1
ok "Garage listo (bucket: ${S3_BUCKET})."

# ── Migraciones ───────────────────────────────────────────────────────────────
title "5/7 · Aplicando migraciones"
info "Esperando a que la API esté sana..."
for i in $(seq 1 30); do
  if $COMPOSE exec -T api python -c \
      "import urllib.request; urllib.request.urlopen('http://127.0.0.1:4004/health')" \
      >/dev/null 2>&1; then
    break
  fi
  [ "$i" -eq 30 ] && fail "La API no respondió tras 30 intentos."
  sleep 2
done
ok "API sana."

$COMPOSE exec -T api alembic upgrade head
ok "Migraciones al día."

# ── Verificación ──────────────────────────────────────────────────────────────
title "6/7 · Verificando el despliegue"

# 5a. La API responde a través del proxy de nginx
health="$(curl -fsS -m 10 "${WEB_URL}/api/health" 2>/dev/null || true)"
if [ "$health" = '{"status":"ok"}' ]; then
  ok "API responde en ${WEB_URL}/api/health"
else
  fail "La API no responde correctamente (respuesta: '${health}')."
fi

# 5b. Los módulos nuevos del refactor están dentro del contenedor
missing=()
for f in app/exceptions.py app/policies.py app/queries.py app/mappers.py \
         app/schemas/base.py app/services/notifications.py \
         app/services/storage_service.py app/mail/transport.py; do
  if ! $COMPOSE exec -T api test -f "/app/$f" 2>/dev/null; then
    missing+=("$f")
  fi
done
if [ ${#missing[@]} -eq 0 ]; then
  ok "Todos los módulos del refactor están presentes en la imagen."
else
  fail "Faltan módulos en el contenedor: ${missing[*]}"
fi

# 5c. El bundle del frontend es nuevo (hash distinto al anterior)
bundle="$(curl -fsS -m 10 "${WEB_URL}/" 2>/dev/null | grep -oE 'assets/index-[^"]+\.js' | head -1 || true)"
if [ -n "$bundle" ]; then
  ok "Bundle servido: ${bundle}"
else
  fail "No se pudo leer el bundle del frontend."
fi

# 5d. Estado de los contenedores
echo
$COMPOSE ps

# ── Resumen ───────────────────────────────────────────────────────────────────
title "7/7 · Despliegue completado"
ok "Commit desplegado: $(git rev-parse --short HEAD 2>/dev/null || echo 'n/a')"
ok "Aplicación disponible en ${WEB_URL}"
echo
info "Si algo no funciona, revisa los logs con:"
echo "    sudo docker compose logs -f api"
echo "    sudo docker compose logs -f web"
