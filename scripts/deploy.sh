#!/usr/bin/env bash
#
# Despliegue de Remaket con Docker Compose.
#
# Reconstruye las imágenes (el código se copia dentro de la imagen, no hay
# volúmenes de código) y recrea los contenedores. La inicialización de Garage
# (storage-init) y las migraciones (migrate) forman parte de docker-compose.yml:
# la API solo arranca cuando ambas han terminado bien.
#
# Uso:
#   sudo ./scripts/deploy.sh
#
# Variables opcionales:
#   WEB_URL           URL pública para las comprobaciones (por defecto http://localhost:3003)
#   GARAGE_CAPACITY   capacidad del nodo de Garage en el primer despliegue (por defecto 10G)
#   REMAKET_VERSION   versión que se construye (por defecto, el commit: ver docs/DESPLIEGUE.md)
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB_URL="${WEB_URL:-http://localhost:3003}"
COMPOSE=(docker compose)   # solo docker-compose.yml: compose.dev.yml nunca en producción
WAIT_TIMEOUT=300

# ── Salida ────────────────────────────────────────────────────────────────────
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

# ── Pasos ─────────────────────────────────────────────────────────────────────

# Docker disponible, .env presente y aviso si el árbol de trabajo está sucio.
preflight() {
  title "1/4 · Comprobaciones previas"

  command -v docker >/dev/null 2>&1 || fail "docker no está instalado."
  docker compose version >/dev/null 2>&1 || fail "docker compose no está disponible."
  docker info >/dev/null 2>&1 || fail "No se puede hablar con el daemon de Docker. Ejecuta este script con sudo."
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
}

# Construye las imágenes de la aplicación. La versión (el commit) va a la API y
# al bundle de la web: si no coinciden, la web avisa de que hay una nueva.
build() {
  title "2/4 · Construyendo imágenes"
  # safe.directory: con sudo, git se niega a leer un repositorio de otro usuario.
  export REMAKET_VERSION="${REMAKET_VERSION:-$(git -c safe.directory="$REPO_ROOT" describe --always --dirty --abbrev=12 --exclude='*' 2>/dev/null || echo dev)}"
  info "Versión: ${REMAKET_VERSION}"
  info "Esto puede tardar varios minutos (npm ci + vite build + pip install)."
  "${COMPOSE[@]}" build --pull
  ok "Imágenes construidas."
}

# Recrea los contenedores y espera a que todo esté sano. Incluye storage-init
# y migrate, que se ejecutan antes de que arranque la API.
start() {
  title "3/4 · Arrancando servicios"
  info "Inicialización de Garage, migraciones y arranque (máx. ${WAIT_TIMEOUT}s)."
  if ! "${COMPOSE[@]}" up -d --remove-orphans --wait --wait-timeout "$WAIT_TIMEOUT"; then
    echo
    "${COMPOSE[@]}" ps -a
    for service in storage-init migrate api isard-worker gateway-monitor-worker retention-worker; do
      echo
      echo "${BOLD}── logs: ${service}${NC}"
      "${COMPOSE[@]}" logs --no-log-prefix --tail 20 "$service" || true
    done
    fail "Algún servicio no arrancó correctamente (ver logs arriba)."
  fi
  ok "Almacenamiento inicializado, migraciones aplicadas y servicios sanos."
}

# Comprueba desde fuera que la aplicación responde a través de nginx.
verify() {
  title "4/4 · Verificando el despliegue"

  local health bundle
  health="$(curl -fsS -m 10 "${WEB_URL}/api/health" 2>/dev/null || true)"
  [ "$health" = "{\"status\":\"ok\",\"version\":\"${REMAKET_VERSION}\"}" ] \
    || fail "La API no responde con la versión ${REMAKET_VERSION} en ${WEB_URL}/api/health (respuesta: '${health}')."
  ok "API responde en ${WEB_URL}/api/health (versión ${REMAKET_VERSION})"

  bundle="$(curl -fsS -m 10 "${WEB_URL}/" 2>/dev/null | grep -oE 'assets/index-[^"]+\.js' | head -1 || true)"
  [ -n "$bundle" ] || fail "No se pudo leer el bundle del frontend en ${WEB_URL}/."
  ok "Bundle servido: ${bundle}"

  echo
  "${COMPOSE[@]}" ps
}

summary() {
  title "Despliegue completado"
  ok "Commit desplegado: $(git rev-parse --short HEAD 2>/dev/null || echo 'n/a')"
  ok "Aplicación disponible en ${WEB_URL}"
  echo
  info "Si algo no funciona, revisa los logs con:"
  echo "    sudo docker compose logs -f api"
  echo "    sudo docker compose logs -f isard-worker"
  echo "    sudo docker compose logs -f web"
}

main() {
  cd "$REPO_ROOT"
  preflight
  build
  start
  verify
  summary
}

main "$@"
