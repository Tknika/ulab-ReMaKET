#!/usr/bin/env bash
# Gateway MikroTik virtual (CHR) para desarrollar y probar los gateways de las
# maquetas sin hardware. Ver docs/GATEWAYS.md.
#
#   scripts/chr-dev.sh [start]          descarga CHR (si falta) y lo arranca
#   scripts/chr-dev.sh exec '<orden>'   ejecuta una orden de RouterOS (p. ej. la de alta)
#   scripts/chr-dev.sh log              últimas líneas del log del gateway
#   scripts/chr-dev.sh stop             lo para (el disco se conserva)
#   scripts/chr-dev.sh reset            lo para y borra el disco (vuelve a fábrica)
#
# Red de QEMU en modo usuario: el gateway sale a Internet a través del equipo y
# ve al propio equipo como 10.0.2.2. Su API REST queda en 127.0.0.1:$CHR_REST_PORT
# (usuario admin sin contraseña: es una VM local y desechable).
#
# Variables: CHR_VERSION (por defecto, la estable actual), CHR_REST_PORT (8780),
# CHR_DIR (~/.cache/remaket/chr).
set -euo pipefail

CHR_DIR="${CHR_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/remaket/chr}"
CHR_REST_PORT="${CHR_REST_PORT:-8780}"
PIDFILE="$CHR_DIR/qemu.pid"
DISK="$CHR_DIR/disk.img"
REST="http://127.0.0.1:$CHR_REST_PORT/rest"

running() { [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

start() {
  command -v qemu-system-x86_64 >/dev/null || { echo "Falta qemu-system-x86_64 (paquete qemu-system-x86)." >&2; exit 1; }
  if running; then echo "CHR ya está en marcha (REST en $REST)."; return; fi
  mkdir -p "$CHR_DIR"
  if [[ ! -f "$DISK" ]]; then
    local version="${CHR_VERSION:-}"
    [[ -n "$version" ]] || version="$(curl -fsS https://upgrade.mikrotik.com/routeros/NEWESTa7.stable | cut -d' ' -f1)"
    echo "Descargando CHR $version…"
    curl -fsSL -o "$CHR_DIR/chr.zip" "https://download.mikrotik.com/routeros/$version/chr-$version.img.zip"
    unzip -o -q "$CHR_DIR/chr.zip" -d "$CHR_DIR"
    mv "$CHR_DIR/chr-$version.img" "$DISK"
    rm -f "$CHR_DIR/chr.zip"
  fi
  local accel=(-accel tcg)
  [[ -w /dev/kvm ]] && accel=(-enable-kvm)
  qemu-system-x86_64 "${accel[@]}" -m 256 -smp 1 -display none -monitor none \
    -serial "file:$CHR_DIR/serial.log" -daemonize -pidfile "$PIDFILE" \
    -drive "file=$DISK,format=raw,if=virtio" \
    -netdev "user,id=wan,hostfwd=tcp:127.0.0.1:$CHR_REST_PORT-:80" \
    -device virtio-net-pci,netdev=wan
  echo -n "Arrancando CHR"
  for _ in $(seq 1 60); do
    if curl -fs -m 2 -u admin: -o /dev/null "$REST/system/resource"; then
      echo; echo "CHR listo: REST en $REST"; return
    fi
    echo -n "."; sleep 2
  done
  echo; echo "CHR no responde; mira $CHR_DIR/serial.log" >&2; exit 1
}

exec_cmd() {
  running || { echo "CHR no está en marcha: scripts/chr-dev.sh start" >&2; exit 1; }
  local body
  body="$(python3 -c 'import json,sys; print(json.dumps({"script": sys.argv[1], "as-string": ""}))' "$1")"
  curl -fsS -u admin: -H 'content-type: application/json' -d "$body" "$REST/execute" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin).get("ret", ""))'
}

stop() {
  if running; then kill "$(cat "$PIDFILE")"; echo "CHR parado."; else echo "CHR no estaba en marcha."; fi
  rm -f "$PIDFILE"
}

case "${1:-start}" in
  start) start ;;
  exec) [[ $# -ge 2 ]] || { echo "Uso: $0 exec '<orden de RouterOS>'" >&2; exit 2; }; exec_cmd "$2" ;;
  log) curl -fsS -u admin: "$REST/log" | python3 -c 'import json,sys; [print(l["time"], l["topics"], l["message"]) for l in json.load(sys.stdin)[-20:]]' ;;
  stop) stop ;;
  reset) stop; rm -f "$DISK"; echo "Disco borrado: el próximo start arranca de fábrica." ;;
  *) sed -n '2,10p' "$0" >&2; exit 2 ;;
esac
