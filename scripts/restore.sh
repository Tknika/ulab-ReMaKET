#!/usr/bin/env bash
# Restaura ReMaKET desde una copia de seguridad de scripts/backup.sh.
#
#   scripts/restore.sh --yes [--snapshot ID] [--from-host NOMBRE] [--isolated]
#
# Pensado para un servidor recién instalado con el playbook (o el mismo
# servidor, para volver a una copia): SUSTITUYE la base de datos, los ficheros
# subidos y los secretos por los de la copia. Normalmente se lanza con el
# playbook (`ansible-playbook site.yml restore.yml -e restore_confirm=true`),
# que además vuelve a aplicar los valores del inventario. Ver «Copias de
# seguridad» en docs/DESPLIEGUE.md.
#
#   --snapshot ID      copia que se restaura (por defecto, la última de --from-host)
#   --from-host NOMBRE servidor cuyas copias se buscan (por defecto, BACKUP_HOST)
#   --isolated         prueba de restauración: no arranca isard-worker ni
#                      gateway-monitor-worker e ISARD_ENABLED=false, para que el
#                      servidor restaurado no toque IsardVDI ni avise a nadie
#
# Pasos:
#   1. Busca la copia y comprueba que su versión de ReMaKET no es posterior a
#      la desplegada (las migraciones solo van hacia delante).
#   2. Descarga la copia (restic restore) en BACKUP_RESTORE_DIR.
#   3. Para todo menos PostgreSQL y Garage.
#   4. Secretos: .env e isard.env de la copia, salvo las claves de este Garage
#      (GARAGE_RPC_SECRET, GARAGE_ADMIN_TOKEN, S3_ACCESS_KEY, S3_SECRET_KEY), que
#      pertenecen a la instalación y no a los datos. Los anteriores quedan en
#      before-restore.env e isard.before-restore.env.
#   5. Base de datos: la recrea entera y carga la copia (pg_restore).
#   6. Ficheros: deja el bucket de Garage igual que en la copia (rclone sync).
#   7. Arranca (`up --wait`: migrate aplica las migraciones que falten).
set -Eeuo pipefail

cd "$(dirname "$0")/.."

usage() { sed -n '2,/^set -E/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit "${1:-0}"; }

SNAPSHOT=""
FROM_HOST=""
ISOLATED=false
CONFIRMED=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --snapshot) SNAPSHOT="$2"; shift 2 ;;
    --from-host) FROM_HOST="$2"; shift 2 ;;
    --isolated) ISOLATED=true; shift ;;
    --yes) CONFIRMED=true; shift ;;
    -h|--help) usage ;;
    *) echo "Opción desconocida: $1" >&2; usage 1 ;;
  esac
done

if [[ -f backup.env ]]; then
  set -a
  # shellcheck disable=SC1091
  . ./backup.env
  set +a
fi

read -r -a COMPOSE <<< "${BACKUP_COMPOSE:-docker compose}"
# Sin las líneas de progreso de `docker compose run` (Creating, Created…) en el journal.
export COMPOSE_PROGRESS="${COMPOSE_PROGRESS:-quiet}"
export BACKUP_DIR="${BACKUP_DIR:-/var/backups/remaket}"
export BACKUP_RESTORE_DIR="${BACKUP_RESTORE_DIR:-/var/backups/remaket-restore}"
FROM_HOST="${FROM_HOST:-${BACKUP_HOST:-$(hostname -f)}}"
#: Claves de .env que pertenecen a este Garage, no a los datos: se conservan.
KEEP_KEYS=(GARAGE_RPC_SECRET GARAGE_ADMIN_TOKEN S3_ACCESS_KEY S3_SECRET_KEY)
#: Servicios que actúan por su cuenta (IsardVDI, avisos): no arrancan con --isolated.
ACTIVE_WORKERS=(isard-worker gateway-monitor-worker)

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
fail() { echo "ERROR: $*" >&2; exit 1; }
restic() { "${COMPOSE[@]}" --profile backup run --rm --no-deps -T backup-restic "$@"; }
env_value() { sed -n "s/^$1=//p" "$2" | tail -n 1; }

: "${RESTIC_REPOSITORY:?Falta RESTIC_REPOSITORY (backup.env): ¿están configuradas las copias en el playbook?}"
: "${RESTIC_PASSWORD:?Falta RESTIC_PASSWORD (backup.env)}"
$CONFIRMED || fail "La restauración sustituye la base de datos, los ficheros y los secretos de este servidor. Repite con --yes."
[[ -f .env ]] || fail "No hay .env: instala antes ReMaKET con el playbook (o make env)."

T0=$SECONDS
# Antes de cualquier `docker compose run`, que crearía los directorios como root.
mkdir -p "$BACKUP_DIR" "$BACKUP_RESTORE_DIR"
chmod 700 "$BACKUP_DIR" "$BACKUP_RESTORE_DIR"

# ── 1. Copia y versión ────────────────────────────────────────────────────────
log "Buscando la copia en $RESTIC_REPOSITORY (servidor $FROM_HOST)"
if [[ -n "$SNAPSHOT" ]]; then
  SNAPSHOTS_JSON="$(restic snapshots --json "$SNAPSHOT")"
else
  SNAPSHOTS_JSON="$(restic snapshots --json --host "$FROM_HOST" --tag remaket --latest 1)"
fi
read -r SNAPSHOT_ID SNAPSHOT_TIME BACKUP_VERSION < <(python3 -c '
import json, sys
snaps = json.loads(sys.stdin.read() or "[]")
if not snaps:
    sys.exit("No hay ninguna copia que coincida")
s = max(snaps, key=lambda s: s["time"])
version = next((t.split("=", 1)[1] for t in s.get("tags") or [] if t.startswith("version=")), "-")
print(s["id"], s["time"][:19], version)
' <<< "$SNAPSHOTS_JSON") || fail "No hay ninguna copia de $FROM_HOST en el repositorio."
log "Copia ${SNAPSHOT_ID:0:8} del $SNAPSHOT_TIME (ReMaKET $BACKUP_VERSION)"

if [[ "$BACKUP_VERSION" != "-" ]]; then
  git cat-file -e "$BACKUP_VERSION^{commit}" 2>/dev/null \
    || fail "La copia es de la versión $BACKUP_VERSION, que no está en este repositorio: despliega una versión que la incluya (git fetch)."
  git merge-base --is-ancestor "$BACKUP_VERSION" HEAD \
    || fail "La copia es de la versión $BACKUP_VERSION, posterior a la desplegada ($(git rev-parse --short=12 HEAD)): despliega al menos esa versión (remaket_version) y repite."
fi

# ── 2. Descarga ───────────────────────────────────────────────────────────────
log "Descargando la copia"
"${COMPOSE[@]}" --profile backup run --rm --no-deps -T --entrypoint rm backup-restic -rf /restore/backup
restic restore "$SNAPSHOT_ID" --target /restore
SRC="$BACKUP_RESTORE_DIR/backup"
[[ -s "$SRC/database/remaket.dump" ]] || fail "La copia no tiene la base de datos (database/remaket.dump)."
[[ -f "$SRC/config/.env" ]] || fail "La copia no tiene .env (config/.env)."

# ── 3. Parada ─────────────────────────────────────────────────────────────────
log "Parando todo menos PostgreSQL y Garage"
mapfile -t SERVICES < <("${COMPOSE[@]}" config --services | grep -vxE 'postgres|garage')
"${COMPOSE[@]}" stop "${SERVICES[@]}"
"${COMPOSE[@]}" up -d --wait postgres garage

# ── 4. Secretos ───────────────────────────────────────────────────────────────
log "Restaurando .env e isard.env (se conservan ${KEEP_KEYS[*]})"
cp -p .env before-restore.env
if [[ -f isard.env ]]; then cp -p isard.env isard.before-restore.env; fi
python3 - "$SRC/config/.env" .env "${KEEP_KEYS[@]}" <<'PY'
import re, sys
from pathlib import Path

backup, current, keep = Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:])
pattern = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
kept = {}
for line in current.read_text().splitlines():
    m = pattern.match(line)
    if m and m.group(1) in keep:
        kept[m.group(1)] = line
out = []
for line in backup.read_text().splitlines():
    m = pattern.match(line)
    out.append(kept.pop(m.group(1), line) if m and m.group(1) in keep else line)
out += kept.values()  # las que la copia no tuviera
current.write_text("\n".join(out) + "\n")
PY
if [[ -f "$SRC/config/isard.env" ]]; then cp "$SRC/config/isard.env" isard.env; fi
if $ISOLATED && [[ -f isard.env ]]; then
  if grep -q '^ISARD_ENABLED=' isard.env; then
    sed -i 's/^ISARD_ENABLED=.*/ISARD_ENABLED=false/' isard.env
  else
    echo 'ISARD_ENABLED=false' >> isard.env
  fi
fi
chmod 600 .env before-restore.env
for f in isard.env isard.before-restore.env; do if [[ -f "$f" ]]; then chmod 600 "$f"; fi; done
# Claves que pida esta versión y no tuviera la copia (si es anterior).
scripts/init-env.sh --update

# ── 5. Base de datos ──────────────────────────────────────────────────────────
log "Restaurando la base de datos"
"${COMPOSE[@]}" exec -T postgres sh -c 'dropdb -U postgres --if-exists --force remaket && createdb -U postgres remaket'
"${COMPOSE[@]}" exec -T postgres pg_restore -U postgres --dbname=remaket --no-owner --exit-on-error < "$SRC/database/remaket.dump"

# ── 6. Ficheros ───────────────────────────────────────────────────────────────
log "Restaurando los ficheros subidos"
BUCKET="$(env_value S3_BUCKET .env)"
"${COMPOSE[@]}" run --rm storage-init
"${COMPOSE[@]}" --profile backup run --rm -T backup-files sync /restore/backup/files "garage:$BUCKET"

# ── 7. Arranque ───────────────────────────────────────────────────────────────
log "Arrancando ReMaKET"
UP=(up -d --wait --remove-orphans)
if $ISOLATED; then
  for w in "${ACTIVE_WORKERS[@]}"; do UP+=(--scale "$w=0"); done
fi
"${COMPOSE[@]}" "${UP[@]}"

log "Restauración terminada en $(( (SECONDS - T0) / 60 )) min $(( (SECONDS - T0) % 60 )) s: copia ${SNAPSHOT_ID:0:8} del $SNAPSHOT_TIME (ReMaKET $BACKUP_VERSION)."
if $ISOLATED; then
  log "Modo aislado: isard-worker y gateway-monitor-worker parados e ISARD_ENABLED=false."
fi
