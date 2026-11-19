#!/usr/bin/env bash
#
# Verifica las migraciones de Alembic contra un PostgreSQL real:
#
#   1. upgrade head   — el esquema se construye desde una base vacía
#   2. alembic check  — los modelos SQLAlchemy coinciden con las migraciones
#   3. downgrade base — todas las migraciones son reversibles
#   4. upgrade head   — y se pueden volver a aplicar
#   5. seed.py        — los datos demo se cargan sobre el esquema resultante
#
# Los tests unitarios usan SQLite + create_all(), así que nunca ejecutan las
# migraciones: este script cubre ese hueco.
#
# ¿Contra qué base de datos?
#   - Si MIGRATIONS_DATABASE_URL está definida (CI), se usa esa base. Debe
#     estar VACÍA: el script la destruye con `downgrade base`.
#   - Si no, levanta un PostgreSQL desechable con Docker y lo elimina al acabar.
#
# Se usa MIGRATIONS_DATABASE_URL y no DATABASE_URL a propósito, para que un
# DATABASE_URL de desarrollo exportado en la shell nunca se borre por error.
#
# Uso:
#   scripts/check-migrations.sh            # o: make test-migrations
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
PG_IMAGE="${PG_IMAGE:-postgres:15.20-alpine}"

step() { echo; echo "▸ $*"; }
fail() { echo "✗ $*" >&2; exit 1; }

# ── Base de datos ─────────────────────────────────────────────────────────────
if [ -z "${MIGRATIONS_DATABASE_URL:-}" ]; then
  command -v docker >/dev/null 2>&1 \
    || fail "Docker no está disponible y MIGRATIONS_DATABASE_URL no está definida."

  container="remaket-migrations-$$"
  trap 'docker rm -f "$container" >/dev/null 2>&1 || true' EXIT

  step "Levantando PostgreSQL desechable ($PG_IMAGE)"
  docker run -d --name "$container" \
    -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=remaket \
    -p 127.0.0.1::5432 "$PG_IMAGE" >/dev/null

  # Se comprueba por TCP: durante la inicialización la imagen arranca un
  # servidor temporal que solo escucha por socket Unix y luego se reinicia.
  for i in $(seq 1 30); do
    docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d remaket >/dev/null 2>&1 && break
    [ "$i" -eq 30 ] && fail "PostgreSQL no arrancó a tiempo."
    sleep 1
  done
  port="$(docker port "$container" 5432/tcp | head -1 | sed 's/.*://')"
  MIGRATIONS_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:${port}/remaket"
fi

export DATABASE_URL="$MIGRATIONS_DATABASE_URL"
cd "$REPO_ROOT/backend"

# Salvaguarda: este script borra el esquema, así que solo acepta bases vacías.
"$PYTHON" - <<'PY' || fail "La base de datos no está vacía. Este script la destruye; usa una base desechable."
import os, sys, time
from sqlalchemy import create_engine, inspect

engine = create_engine(os.environ["DATABASE_URL"])
for attempt in range(30):
    try:
        with engine.connect() as conn:
            tables = inspect(conn).get_table_names()
        break
    except Exception:
        if attempt == 29:
            raise
        time.sleep(1)
sys.exit(1 if tables else 0)
PY

step "1/5 · alembic upgrade head"
"$PYTHON" -m alembic upgrade head

step "2/5 · alembic check (modelos ↔ migraciones)"
"$PYTHON" -m alembic check

step "3/5 · alembic downgrade base"
"$PYTHON" -m alembic downgrade base

step "4/5 · alembic upgrade head (de nuevo)"
"$PYTHON" -m alembic upgrade head

step "5/5 · seed.py"
"$PYTHON" seed.py

echo
echo "✓ Migraciones verificadas."
