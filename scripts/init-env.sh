#!/usr/bin/env bash
#
# Crea .env a partir de .env.example, rellenando los secretos con valores
# aleatorios en el formato que exige cada servicio:
#
#   JWT_SECRET, GARAGE_ADMIN_TOKEN, SERVER_API_KEY  64 hex
#   GARAGE_RPC_SECRET                               64 hex (Garage no arranca con otro formato)
#   S3_ACCESS_KEY                                   "GK" + 24 hex (formato de Garage)
#   S3_SECRET_KEY                                   64 hex
#   GATEWAY_SECRETS_KEY                             clave Fernet (32 bytes en base64url)
#   ISARD_PASSWORD_PUBLIC_KEY / ..._PRIVATE_KEY     par RSA 3072 (PEM en base64): la
#                                                   pública en .env, la privada en isard.env
#
# El resto de valores se copian tal cual de .env.example. Nunca sobrescribe un
# .env existente: si quieres regenerarlo, bórralo antes (y ten en cuenta que
# Garage ya tendrá importada la clave S3 anterior: `make reset`).
#
# También crea isard.env a partir de isard.env.example si no existe; si ya
# existe, solo le pone la clave privada nueva (tiene que casar con la pública).
#
# Uso:
#   scripts/init-env.sh        # o: make env
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -e .env ]; then
  echo "✗ Ya existe un .env; no se sobrescribe. Bórralo antes si quieres regenerarlo." >&2
  exit 1
fi
command -v openssl >/dev/null 2>&1 || { echo "✗ Se necesita openssl." >&2; exit 1; }

hex() { openssl rand -hex "$1"; }

# Par de claves para cifrar las contraseñas que la API pasa al worker.
private_pem="$(openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 2>/dev/null)"
public_key="$(printf '%s\n' "$private_pem" | openssl pkey -pubout | openssl base64 -A)"
private_key="$(printf '%s\n' "$private_pem" | openssl base64 -A)"

# tr elimina los CRLF que pueda traer .env.example.
tr -d '\r' < .env.example | sed \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(hex 32)|" \
  -e "s|^SERVER_API_KEY=.*|SERVER_API_KEY=$(hex 32)|" \
  -e "s|^GARAGE_RPC_SECRET=.*|GARAGE_RPC_SECRET=$(hex 32)|" \
  -e "s|^GARAGE_ADMIN_TOKEN=.*|GARAGE_ADMIN_TOKEN=$(hex 32)|" \
  -e "s|^S3_ACCESS_KEY=.*|S3_ACCESS_KEY=GK$(hex 12)|" \
  -e "s|^S3_SECRET_KEY=.*|S3_SECRET_KEY=$(hex 32)|" \
  -e "s|^GATEWAY_SECRETS_KEY=.*|GATEWAY_SECRETS_KEY=$(openssl rand -base64 32 | tr '+/' '-_')|" \
  -e "s|^ISARD_PASSWORD_PUBLIC_KEY=.*|ISARD_PASSWORD_PUBLIC_KEY=${public_key}|" \
  > .env
chmod 600 .env

if [ -e isard.env ]; then
  tmp="$(mktemp)"
  grep -v '^ISARD_PASSWORD_PRIVATE_KEY=' isard.env > "$tmp" || true
  echo "ISARD_PASSWORD_PRIVATE_KEY=${private_key}" >> "$tmp"
  cat "$tmp" > isard.env && rm -f "$tmp"
  echo "✓ isard.env existente: clave privada actualizada."
else
  tr -d '\r' < isard.env.example \
    | sed -e "s|^ISARD_PASSWORD_PRIVATE_KEY=.*|ISARD_PASSWORD_PRIVATE_KEY=${private_key}|" > isard.env
  echo "✓ isard.env creado (rellena la conexión con IsardVDI)."
fi
chmod 600 isard.env

echo "✓ .env creado con secretos aleatorios."
