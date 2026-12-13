#!/usr/bin/env bash
# Copia de seguridad completa del servidor de ReMaKET.
#
#   scripts/backup.sh           (desde el directorio de ReMaKET, p. ej. /opt/remaket)
#
# En los servidores lo ejecuta cada noche el temporizador remaket-backup.timer
# que instala el playbook de Ansible (rol `backup`); a mano:
# `sudo systemctl start remaket-backup`. Ver «Copias de seguridad» en
# docs/DESPLIEGUE.md.
#
# Qué copia, sin parar el servicio:
#   - la base de datos (pg_dump, consistente en caliente);
#   - los ficheros subidos (el bucket de Garage, por su API S3, con rclone);
#   - la configuración y los secretos (.env e isard.env).
# Lo deja en BACKUP_DIR y lo sube con restic (cifrado y deduplicado) al
# repositorio de backup.env; después aplica la retención. Al terminar, bien o
# mal, lo registra en ReMaKET (python -m app.cli.backup_report), que lo muestra
# a la administración y le avisa por correo si ha fallado.
#
# Configuración (backup.env, junto a .env; la escribe el playbook):
#   RESTIC_REPOSITORY, RESTIC_PASSWORD y las credenciales del repositorio
#     (p. ej. AWS_ACCESS_KEY_ID y AWS_SECRET_ACCESS_KEY para S3)
#   BACKUP_HOST         nombre con el que se firman las copias (por defecto, el del servidor)
#   BACKUP_KEEP_DAILY, BACKUP_KEEP_WEEKLY, BACKUP_KEEP_MONTHLY   retención (7, 4, 6)
#   BACKUP_DIR          directorio local de trabajo (/var/backups/remaket)
#   BACKUP_COMPOSE      orden de Docker Compose (por defecto, `docker compose`)
set -Eeuo pipefail

cd "$(dirname "$0")/.."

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
BACKUP_HOST="${BACKUP_HOST:-$(hostname -f)}"
KEEP_DAILY="${BACKUP_KEEP_DAILY:-7}"
KEEP_WEEKLY="${BACKUP_KEEP_WEEKLY:-4}"
KEEP_MONTHLY="${BACKUP_KEEP_MONTHLY:-6}"

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
restic() { "${COMPOSE[@]}" --profile backup run --rm --no-deps -T backup-restic "$@"; }

# Valor de una clave de .env (la última, como la lee Docker Compose).
env_value() { sed -n "s/^$1=//p" .env | tail -n 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

backup() {
  : "${RESTIC_REPOSITORY:?Falta RESTIC_REPOSITORY (backup.env): ¿están configuradas las copias en el playbook?}"
  : "${RESTIC_PASSWORD:?Falta RESTIC_PASSWORD (backup.env)}"

  mkdir -p "$BACKUP_DIR"/{database,files,config} "$BACKUP_RESTORE_DIR"
  chmod 700 "$BACKUP_DIR" "$BACKUP_RESTORE_DIR"

  log "Base de datos (pg_dump)"
  "${COMPOSE[@]}" exec -T postgres pg_dump -U postgres --format=custom remaket > "$BACKUP_DIR/database/remaket.dump.tmp"
  mv "$BACKUP_DIR/database/remaket.dump.tmp" "$BACKUP_DIR/database/remaket.dump"

  log "Ficheros subidos (bucket de Garage)"
  local bucket
  bucket="$(env_value S3_BUCKET)"
  [[ -n "$bucket" ]] || { echo "Falta S3_BUCKET en .env" >&2; return 1; }
  "${COMPOSE[@]}" --profile backup run --rm -T backup-files sync "garage:$bucket" /backup/files

  log "Configuración y secretos (.env, isard.env)"
  install -m 600 .env "$BACKUP_DIR/config/.env"
  if [[ -f isard.env ]]; then install -m 600 isard.env "$BACKUP_DIR/config/isard.env"; fi
  git rev-parse HEAD > "$BACKUP_DIR/VERSION"

  # Solo si restic dice que no existe (código 10): ante un error de red o una
  # contraseña equivocada, la copia falla en vez de crear otro repositorio.
  local rc=0
  restic cat config > /dev/null || rc=$?
  if [[ $rc -eq 10 ]]; then
    log "Repositorio nuevo: se inicializa"
    restic init
  elif [[ $rc -ne 0 ]]; then
    echo "No se puede abrir el repositorio (restic, código $rc)" >&2
    return "$rc"
  fi

  log "Subida al repositorio (restic backup)"
  restic backup /backup --host "$BACKUP_HOST" --tag remaket --tag "version=$VERSION" --json > "$WORK/backup.json"
  grep '"message_type":"summary"' "$WORK/backup.json"

  log "Retención: $KEEP_DAILY diarias, $KEEP_WEEKLY semanales, $KEEP_MONTHLY mensuales"
  restic forget --host "$BACKUP_HOST" --tag remaket \
    --keep-daily "$KEEP_DAILY" --keep-weekly "$KEEP_WEEKLY" --keep-monthly "$KEEP_MONTHLY" --prune
  restic snapshots --host "$BACKUP_HOST" --tag remaket --json > "$WORK/snapshots.json"
}

# Registra la copia en ReMaKET. Si no se puede (API parada), lo dice y sigue:
# el fallo de la copia ya queda en el journal.
report() {
  local ok=$1
  python3 - "$ok" "$WORK" <<'PY' | "${COMPOSE[@]}" exec -T api python -m app.cli.backup_report \
    || log "AVISO: no se ha podido registrar la copia en ReMaKET"
import json, os, re, sys
from pathlib import Path

ok, work = sys.argv[1] == "1", Path(sys.argv[2])
report = {
    "started_at": os.environ["STARTED_AT"],
    "finished_at": os.environ["FINISHED_AT"],
    "succeeded": ok,
    "host": os.environ["BACKUP_HOST"],
    "repository": re.sub(r"(?<=://)[^/@]*@", "", os.environ.get("RESTIC_REPOSITORY", "")) or None,
    "keep_daily": int(os.environ["KEEP_DAILY"]),
    "keep_weekly": int(os.environ["KEEP_WEEKLY"]),
    "keep_monthly": int(os.environ["KEEP_MONTHLY"]),
}
if ok:
    summary = next(
        json.loads(line) for line in (work / "backup.json").read_text().splitlines()
        if '"message_type":"summary"' in line
    )
    report |= {
        "snapshot_id": summary["snapshot_id"],
        "total_bytes": summary["total_bytes_processed"],
        "added_bytes": summary["data_added"],
        "snapshot_count": len(json.loads((work / "snapshots.json").read_text())),
    }
else:
    lines = (work / "output.log").read_text(errors="replace").splitlines()
    report["error"] = "\n".join(lines[-30:])
print(json.dumps(report))
PY
}

# Una sola copia a la vez.
mkdir -p "$BACKUP_DIR"
exec 9> "$BACKUP_DIR/.lock"
flock -n 9 || { log "Ya hay una copia en marcha"; exit 1; }

VERSION="$(git rev-parse --short=12 HEAD)"
export BACKUP_HOST KEEP_DAILY KEEP_WEEKLY KEEP_MONTHLY
export STARTED_AT
STARTED_AT="$(date -u +%FT%TZ)"
log "Copia de seguridad de $BACKUP_HOST (ReMaKET $VERSION) en ${RESTIC_REPOSITORY:-?}"

# En un subshell con su propio `set -e`: dentro de `… || status=$?` bash no lo aplicaría.
set +e
( set -e; backup ) 2>&1 | tee "$WORK/output.log"
status=${PIPESTATUS[0]}
set -e
export FINISHED_AT
FINISHED_AT="$(date -u +%FT%TZ)"

if [[ $status -eq 0 ]]; then
  report 1
  log "Copia terminada"
else
  report 0
  log "LA COPIA HA FALLADO (código $status)"
fi
exit "$status"
