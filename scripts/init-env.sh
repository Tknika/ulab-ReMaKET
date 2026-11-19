#!/usr/bin/env bash
#
# Crea .env a partir de .env.example, rellenando los secretos con valores
# aleatorios en el formato que exige cada servicio:
#
#   JWT_SECRET, GARAGE_ADMIN_TOKEN, SERVER_API_KEY  64 hex
#   GARAGE_RPC_SECRET                               64 hex (Garage no arranca con otro formato)
#   S3_ACCESS_KEY                                   "GK" + 24 hex (formato de Garage)
#   S3_SECRET_KEY                                   64 hex
#
# El resto de valores se copian tal cual de .env.example. Nunca sobrescribe un
# .env existente: si quieres regenerarlo, bórralo antes (y ten en cuenta que
# Garage ya tendrá importada la clave S3 anterior: `make reset`).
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

# tr elimina los CRLF que pueda traer .env.example.
tr -d '\r' < .env.example | sed \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(hex 32)|" \
  -e "s|^SERVER_API_KEY=.*|SERVER_API_KEY=$(hex 32)|" \
  -e "s|^GARAGE_RPC_SECRET=.*|GARAGE_RPC_SECRET=$(hex 32)|" \
  -e "s|^GARAGE_ADMIN_TOKEN=.*|GARAGE_ADMIN_TOKEN=$(hex 32)|" \
  -e "s|^S3_ACCESS_KEY=.*|S3_ACCESS_KEY=GK$(hex 12)|" \
  -e "s|^S3_SECRET_KEY=.*|S3_SECRET_KEY=$(hex 32)|" \
  > .env
chmod 600 .env

echo "✓ .env creado con secretos aleatorios."
