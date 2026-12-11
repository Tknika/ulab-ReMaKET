#!/usr/bin/env bash
#
# Ejecuta los tests unitarios del backend (pytest) contra PostgreSQL.
#
# ¿Contra qué servidor?
#   - Si TEST_DATABASE_URL está definida (CI), se usa ese servidor.
#   - Si no, levanta un PostgreSQL desechable con Docker y lo elimina al acabar.
#
# En ambos casos la suite crea su propia base de datos en el servidor, le
# aplica las migraciones y la elimina al terminar (ver backend/tests/conftest.py):
# la base de datos de la URL no se toca, pero el usuario necesita CREATEDB.
#
# Para iterar más rápido se puede dejar un PostgreSQL levantado y exportar su
# URL en TEST_DATABASE_URL; así pytest se puede lanzar directamente.
#
# Uso:
#   scripts/test-backend.sh [argumentos de pytest]   # o: make test-backend
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
PG_IMAGE="${PG_IMAGE:-postgres:15.20-alpine}"

fail() { echo "✗ $*" >&2; exit 1; }

if [ -z "${TEST_DATABASE_URL:-}" ]; then
  command -v docker >/dev/null 2>&1 \
    || fail "Docker no está disponible y TEST_DATABASE_URL no está definida."

  container="remaket-tests-$$"
  trap 'docker rm -f "$container" >/dev/null 2>&1 || true' EXIT

  echo "▸ Levantando PostgreSQL desechable ($PG_IMAGE)"
  # Sin durabilidad: los datos se tiran al acabar y así los tests van más rápido.
  docker run -d --name "$container" \
    -e POSTGRES_PASSWORD=postgres \
    -p 127.0.0.1::5432 "$PG_IMAGE" \
    -c fsync=off -c synchronous_commit=off -c full_page_writes=off >/dev/null

  # Se comprueba por TCP: durante la inicialización la imagen arranca un
  # servidor temporal que solo escucha por socket Unix y luego se reinicia.
  for i in $(seq 1 30); do
    docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1 && break
    [ "$i" -eq 30 ] && fail "PostgreSQL no arrancó a tiempo."
    sleep 1
  done
  port="$(docker port "$container" 5432/tcp | head -1 | sed 's/.*://')"
  TEST_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:${port}/postgres"
fi

export TEST_DATABASE_URL
cd "$REPO_ROOT/backend"
"$PYTHON" -m pytest "$@"
