#!/usr/bin/env bash
#
# Verifica las migraciones de Alembic contra un PostgreSQL real:
#
#   1. upgrade head   — el esquema se construye desde una base vacía
#   2. alembic check  — los modelos SQLAlchemy coinciden con las migraciones
#                       (tablas, columnas, índices y valores por defecto)
#   3. enums          — los valores de cada enum del modelo existen en
#                       PostgreSQL (alembic check no compara enums nativos)
#   4. downgrade base — todas las migraciones son reversibles
#   5. upgrade head   — y se pueden volver a aplicar
#   6. seed.py        — los datos demo se cargan sobre el esquema resultante
#
# Los tests unitarios ya aplican `upgrade head` sobre una base vacía; este
# script cubre el resto: alembic check, enums, downgrade y seed.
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

export MIGRATIONS_DATABASE_URL
export DATABASE_URL="$MIGRATIONS_DATABASE_URL"
cd "$REPO_ROOT/backend"

# Salvaguarda: este script borra el esquema, así que solo acepta bases vacías.
# Se comprueba la URL *efectiva* (app.config.settings), que es la que usan
# Alembic y seed.py: pydantic-settings ignora mayúsculas, así que una variable
# `database_url` exportada en la shell podría imponerse a DATABASE_URL.
"$PYTHON" - <<'PY' || fail "Salvaguarda: no se ejecuta sobre esta base de datos (ver mensaje anterior)."
import os, sys, time
from sqlalchemy import create_engine, inspect
from app.config import settings, sqlalchemy_database_url

expected = sqlalchemy_database_url(os.environ["MIGRATIONS_DATABASE_URL"])
if settings.database_url != expected:
    print(
        "✗ La configuración de la app no apunta a MIGRATIONS_DATABASE_URL. "
        "¿Hay otra variable database_url (en otra capitalización) exportada?",
        file=sys.stderr,
    )
    sys.exit(1)

engine = create_engine(settings.database_url)
for attempt in range(30):
    try:
        with engine.connect() as conn:
            tables = inspect(conn).get_table_names()
        break
    except Exception:
        if attempt == 29:
            raise
        time.sleep(1)
if tables:
    print("✗ La base de datos no está vacía. Este script la destruye; usa una base desechable.", file=sys.stderr)
    sys.exit(1)
PY

step "1/6 · alembic upgrade head"
"$PYTHON" -m alembic upgrade head

step "2/6 · alembic check (modelos ↔ migraciones)"
"$PYTHON" -m alembic check

step "3/6 · enums (modelos ↔ PostgreSQL)"
"$PYTHON" - <<'PY'
import sys
from sqlalchemy import Enum, create_engine, text
from app.config import settings
from app.database import Base
import app.models  # noqa: F401 – registra todos los modelos

model_enums: dict[str, set[str]] = {}
for table in Base.metadata.tables.values():
    for column in table.columns:
        if isinstance(column.type, Enum) and column.type.native_enum:
            model_enums.setdefault(column.type.name, set()).update(column.type.enums)

with create_engine(settings.database_url).connect() as conn:
    rows = conn.execute(text(
        "SELECT t.typname, e.enumlabel FROM pg_type t JOIN pg_enum e ON e.enumtypid = t.oid"
    )).all()
db_enums: dict[str, set[str]] = {}
for name, label in rows:
    db_enums.setdefault(name, set()).add(label)

errors = 0
for name, labels in sorted(model_enums.items()):
    if name not in db_enums:
        print(f"✗ enum '{name}': no existe en PostgreSQL")
        errors += 1
    elif labels != db_enums[name]:
        print(f"✗ enum '{name}': modelo {sorted(labels)} ≠ PostgreSQL {sorted(db_enums[name])}")
        errors += 1
    else:
        print(f"  enum '{name}': OK")
if errors:
    print("Falta una migración que actualice los enums (ALTER TYPE ... ADD VALUE).")
    sys.exit(1)
PY

step "4/6 · alembic downgrade base"
"$PYTHON" -m alembic downgrade base

step "5/6 · alembic upgrade head (de nuevo)"
"$PYTHON" -m alembic upgrade head

step "6/6 · seed.py"
"$PYTHON" seed.py

echo
echo "✓ Migraciones verificadas."
