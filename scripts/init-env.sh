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
# Con --update completa un .env (e isard.env) que ya existe, tras actualizar el
# código: añade las claves de .env.example que falten (con su valor de ejemplo,
# o generado si es un secreto) y genera los secretos que estén vacíos. Nunca
# cambia un valor que ya exista: regenerar un secreto dejaría ilegible lo que
# se cifró con él. Si no hay .env, lo crea como sin --update. Lo usa el
# playbook de Ansible en cada despliegue.
#
# Uso:
#   scripts/init-env.sh            # o: make env
#   scripts/init-env.sh --update
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

update=false
case "${1:-}" in
  "") ;;
  --update) update=true ;;
  *) echo "Uso: $0 [--update]" >&2; exit 2 ;;
esac

command -v openssl >/dev/null 2>&1 || { echo "✗ Se necesita openssl." >&2; exit 1; }

hex() { openssl rand -hex "$1"; }

# Valor aleatorio para cada secreto que se genera (falla si la clave no es uno).
secret_for() {
  case "$1" in
    JWT_SECRET | SERVER_API_KEY | GARAGE_RPC_SECRET | GARAGE_ADMIN_TOKEN | S3_SECRET_KEY) hex 32 ;;
    S3_ACCESS_KEY) echo "GK$(hex 12)" ;;
    GATEWAY_SECRETS_KEY) openssl rand -base64 32 | tr '+/' '-_' ;;
    *) return 1 ;;
  esac
}

# Par de claves para cifrar las contraseñas que la API pasa al worker
# (variables globales public_key y private_key).
new_keypair() {
  local private_pem
  private_pem="$(openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 2>/dev/null)"
  public_key="$(printf '%s\n' "$private_pem" | openssl pkey -pubout | openssl base64 -A)"
  private_key="$(printf '%s\n' "$private_pem" | openssl base64 -A)"
}

# Pone la clave privada en isard.env (creándolo si no existe).
write_private_key() {
  if [ -e isard.env ]; then
    local tmp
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
}

# Añade a $1 las claves de la plantilla $2 que le falten y genera los secretos
# vacíos. Escribe en la variable global `added` los nombres de las claves
# añadidas (nunca sus valores).
complete_file() {
  local file="$1" example="$2" line key current value header=false
  while IFS= read -r line; do
    [[ $line =~ ^([A-Z][A-Z0-9_]*)= ]] || continue
    key="${BASH_REMATCH[1]}"
    current="$(grep -m1 "^${key}=" "$file" || true)"
    if [ -z "$current" ]; then
      if value="$(secret_for "$key")"; then line="${key}=${value}"; fi
      if ! $header; then
        printf '\n# ── Añadidas por scripts/init-env.sh --update ──\n' >> "$file"
        header=true
      fi
      printf '%s\n' "$line" >> "$file"
      added+=("$key")
    elif [ "$current" = "${key}=" ] && value="$(secret_for "$key")"; then
      sed -i "s|^${key}=\$|${key}=${value}|" "$file"
      added+=("$key")
    fi
  done < <(tr -d '\r' < "$example")
}

if $update && [ -e .env ]; then
  added=()
  complete_file .env .env.example
  [ -e isard.env ] && complete_file isard.env isard.env.example
  # Sin clave pública no se pueden sincronizar contraseñas con IsardVDI: se
  # genera el par (no había nada cifrado con una clave anterior).
  if grep -qx 'ISARD_PASSWORD_PUBLIC_KEY=' .env; then
    new_keypair
    sed -i "s|^ISARD_PASSWORD_PUBLIC_KEY=\$|ISARD_PASSWORD_PUBLIC_KEY=${public_key}|" .env
    write_private_key
    added+=(ISARD_PASSWORD_PUBLIC_KEY)
  elif [ -e isard.env ] && ! grep -q '^ISARD_PASSWORD_PRIVATE_KEY=.' isard.env; then
    echo "! isard.env no tiene la clave privada que casa con ISARD_PASSWORD_PUBLIC_KEY de .env:" \
      "el worker no podrá aplicar contraseñas en IsardVDI. Recupérala de una copia o, si no la" \
      "hay, vacía ISARD_PASSWORD_PUBLIC_KEY y vuelve a ejecutar con --update." >&2
  fi
  chmod 600 .env
  if [ ${#added[@]} -gt 0 ]; then
    echo "✓ Claves añadidas o generadas: ${added[*]}"
  else
    echo "✓ .env ya estaba completo."
  fi
  exit 0
fi

if [ -e .env ]; then
  echo "✗ Ya existe un .env; no se sobrescribe. Bórralo antes si quieres regenerarlo." >&2
  exit 1
fi

new_keypair

# tr elimina los CRLF que pueda traer .env.example.
tr -d '\r' < .env.example | sed \
  -e "s|^JWT_SECRET=.*|JWT_SECRET=$(secret_for JWT_SECRET)|" \
  -e "s|^SERVER_API_KEY=.*|SERVER_API_KEY=$(secret_for SERVER_API_KEY)|" \
  -e "s|^GARAGE_RPC_SECRET=.*|GARAGE_RPC_SECRET=$(secret_for GARAGE_RPC_SECRET)|" \
  -e "s|^GARAGE_ADMIN_TOKEN=.*|GARAGE_ADMIN_TOKEN=$(secret_for GARAGE_ADMIN_TOKEN)|" \
  -e "s|^S3_ACCESS_KEY=.*|S3_ACCESS_KEY=$(secret_for S3_ACCESS_KEY)|" \
  -e "s|^S3_SECRET_KEY=.*|S3_SECRET_KEY=$(secret_for S3_SECRET_KEY)|" \
  -e "s|^GATEWAY_SECRETS_KEY=.*|GATEWAY_SECRETS_KEY=$(secret_for GATEWAY_SECRETS_KEY)|" \
  -e "s|^ISARD_PASSWORD_PUBLIC_KEY=.*|ISARD_PASSWORD_PUBLIC_KEY=${public_key}|" \
  > .env
chmod 600 .env

write_private_key

echo "✓ .env creado con secretos aleatorios."
