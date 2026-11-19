#!/usr/bin/env bash
#
# Genera frontend/src/types/api.generated.ts a partir del OpenAPI del backend.
#
# Es el contrato entre backend y frontend: frontend/src/types/index.ts expone
# los tipos de la API como alias de los generados, así que si un esquema
# Pydantic cambia, vue-tsc señala los componentes afectados.
#
# Uso:
#   scripts/generate-api-types.sh            # regenera el fichero (make contract)
#   scripts/generate-api-types.sh --check    # falla si está desactualizado (make check-contract, CI)
#
# Variables:
#   PYTHON   intérprete con las dependencias del backend (por defecto python3)
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
OUTPUT="frontend/src/types/api.generated.ts"
CHECK=false
[ "${1:-}" = "--check" ] && CHECK=true

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# 1. OpenAPI desde la aplicación FastAPI (sin servidor ni base de datos).
(cd "$REPO_ROOT/backend" && "$PYTHON" export_openapi.py "$tmp/openapi.json")

# 2. Tipos TypeScript. --default-non-nullable false: un campo con valor por
#    defecto es opcional en las peticiones (export_openapi.py ya lo marca como
#    obligatorio en las respuestas).
(cd "$REPO_ROOT/frontend" && npx --no-install openapi-typescript "$tmp/openapi.json" \
  --default-non-nullable false --output "$tmp/generated.ts" >/dev/null)

{
  echo "// Generado con \`make contract\` a partir del OpenAPI del backend. No editar a mano."
  echo "// Para usar estos tipos, importarlos desde '@/types' (ver types/index.ts)."
  echo
  cat "$tmp/generated.ts"
} > "$tmp/api.generated.ts"

cd "$REPO_ROOT"
if $CHECK; then
  if ! diff -u "$OUTPUT" "$tmp/api.generated.ts" > "$tmp/contract.diff"; then
    echo "✗ $OUTPUT no coincide con la API actual." >&2
    echo "  Algún esquema del backend ha cambiado: ejecuta 'make contract' y revisa los errores de 'make lint-frontend'." >&2
    echo >&2
    head -60 "$tmp/contract.diff" >&2
    exit 1
  fi
  echo "✓ Los tipos del frontend coinciden con la API."
else
  cp "$tmp/api.generated.ts" "$OUTPUT"
  echo "✓ $OUTPUT actualizado."
fi
