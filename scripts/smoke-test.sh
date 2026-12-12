#!/usr/bin/env bash
#
# Prueba de humo del entorno de desarrollo levantado con `make up`.
#
# Comprueba que todas las piezas encajan, pasando siempre por nginx como lo
# haría un navegador:
#
#   1. web         nginx sirve el frontend
#   2. api         /api/health responde a través del proxy
#   3. postgres    login del admin demo (migraciones aplicadas y seed cargado)
#   4. garage      un profesor sube un PDF (bucket, clave y permisos listos)
#   5. smtp        "olvidé mi contraseña" genera un correo que llega a Mailpit
#
# Los tests de integración completos son otra cosa (fase 2b): esto solo
# verifica que el stack arranca y está bien cableado.
#
# Uso:
#   scripts/smoke-test.sh        # o: make smoke
#
set -euo pipefail

BASE_URL="${SMOKE_BASE_URL:-http://127.0.0.1:${WEB_BIND_PORT:-3003}}"
MAILPIT_URL="${SMOKE_MAILPIT_URL:-http://127.0.0.1:${MAILPIT_UI_PORT:-8025}}"
DEMO_PASSWORD="${DEMO_PASSWORD:-ChangeMe123!}"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

pass() { echo "✓ $*"; }
fail() { echo "✗ $*" >&2; exit 1; }

# json <campo> : extrae un campo de primer nivel del JSON recibido por stdin.
json() { python3 -c "import json,sys; print(json.load(sys.stdin).get('$1') or '')"; }

login() {
  curl -fsS -m 10 -X POST "$BASE_URL/api/auth/login" \
    -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"$DEMO_PASSWORD\"}" | json access_token
}

echo "Prueba de humo contra $BASE_URL"

# 1. Frontend
curl -fsS -m 10 "$BASE_URL/" | grep -q '<div id="app"' \
  || fail "nginx no sirve el frontend en $BASE_URL/"
pass "web: nginx sirve el frontend"

# 2. API a través del proxy
health="$(curl -fsS -m 10 "$BASE_URL/api/health" || true)"
[[ "$health" == '{"status":"ok",'* ]] || fail "api: /api/health respondió '$health'"
pass "api: /api/health responde a través de nginx ($health)"

# 3. Base de datos: migraciones + seed
admin_token="$(login admin@remaket.local || true)"
[ -n "$admin_token" ] || fail "postgres: no se pudo hacer login con admin@remaket.local (¿migraciones o seed?)"
pass "postgres: login del admin demo"

# 4. Almacenamiento: subida de un PDF
teacher_token="$(login teacher@remaket.local || true)"
[ -n "$teacher_token" ] || fail "postgres: no se pudo hacer login con teacher@remaket.local"
printf '%%PDF-1.4\n%%%%EOF\n' > "$tmp/smoke.pdf"
upload="$(curl -sS -m 30 -w '\n%{http_code}' -H "Authorization: Bearer $teacher_token" \
  -F "file=@$tmp/smoke.pdf;type=application/pdf" "$BASE_URL/api/files/upload")"
[ "$(tail -n1 <<<"$upload")" = "200" ] || fail "garage: la subida falló: $(head -n1 <<<"$upload")"
[ -n "$(head -n1 <<<"$upload" | json url)" ] || fail "garage: la subida no devolvió una URL"
pass "garage: subida de un PDF"

# 5. Correo: forgot-password → Mailpit
curl -fsS -m 10 -X DELETE "$MAILPIT_URL/api/v1/messages" >/dev/null \
  || fail "smtp: Mailpit no responde en $MAILPIT_URL"
curl -fsS -m 10 -X POST "$BASE_URL/api/auth/forgot-password" \
  -H 'Content-Type: application/json' -d '{"email":"student@remaket.local"}' >/dev/null \
  || fail "smtp: /api/auth/forgot-password falló"
for _ in $(seq 1 20); do
  total="$(curl -fsS -m 5 "$MAILPIT_URL/api/v1/search?query=to:student@remaket.local" | json messages_count)"
  [ "${total:-0}" -ge 1 ] && break
  sleep 0.5
done
[ "${total:-0}" -ge 1 ] || fail "smtp: el correo de restablecimiento no llegó a Mailpit"
pass "smtp: el correo de restablecimiento llega a Mailpit"

echo
echo "✓ Stack operativo."
