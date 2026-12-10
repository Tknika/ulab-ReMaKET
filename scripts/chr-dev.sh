#!/usr/bin/env bash
# Gateways virtuales (CHR) para desarrollo y pruebas, sin hardware. Ver docs/GATEWAYS.md.
#
#   scripts/chr-dev.sh [start]          arranca el gateway virtual (descarga CHR si falta)
#   scripts/chr-dev.sh lan              le pone la configuración de fábrica de un hEX (el CHR
#                                       no trae ninguna): bridge "bridge" con ether2 y
#                                       192.168.88.1/24, su DHCP, su cortafuegos y su NAT
#   scripts/chr-dev.sh plc              arranca un segundo CHR como equipo de la maqueta,
#                                       en la LAN del gateway, con 192.168.88.10/24 y sin
#                                       puerta de enlace (responde a ping y por HTTP)
#   scripts/chr-dev.sh exec '<orden>'   ejecuta una orden de RouterOS en el gateway (p. ej. la de alta)
#   scripts/chr-dev.sh log              últimas líneas del log del gateway
#   scripts/chr-dev.sh stop             para el gateway y el equipo (los discos se conservan)
#   scripts/chr-dev.sh reset            los para y borra los discos (vuelven a fábrica)
#
# Red de QEMU en modo usuario: ether1 del gateway sale a Internet a través del equipo y ve al
# propio equipo como 10.0.2.2. ether2 es la LAN de la maqueta: un enlace directo con el equipo
# virtual (socket TCP local, sin permisos de root). Las API REST quedan en 127.0.0.1:$CHR_REST_PORT
# (gateway) y 127.0.0.1:$CHR_PLC_REST_PORT (equipo), usuario admin sin contraseña: son VM locales
# y desechables. Una vez que el gateway aplica su configuración, su contraseña de admin es la que
# custodia ReMaKET (Gateways → Acceso de administración): pásala en CHR_PASSWORD. Además, esa
# configuración cierra la gestión desde la red del centro (ether1, por donde entra el REST):
# pon GATEWAY_MANAGEMENT_NETWORKS=10.0.2.2/32 en el .env de ReMaKET para seguir usándolo.
#
# Variables: CHR_VERSION (por defecto, la estable actual), CHR_REST_PORT (8780),
# CHR_PLC_REST_PORT (8781), CHR_LAN_PORT (12346), CHR_PASSWORD (contraseña de admin del
# gateway; vacía por defecto), CHR_DIR (~/.cache/remaket/chr), CHR_KVM (0 para emular sin KVM,
# mucho más lento; por defecto usa KVM si /dev/kvm es accesible).
set -euo pipefail

CHR_DIR="${CHR_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/remaket/chr}"
CHR_REST_PORT="${CHR_REST_PORT:-8780}"
CHR_PLC_REST_PORT="${CHR_PLC_REST_PORT:-8781}"
CHR_LAN_PORT="${CHR_LAN_PORT:-12346}"
CHR_PASSWORD="${CHR_PASSWORD:-}"
REST="http://127.0.0.1:$CHR_REST_PORT/rest"

pidfile() { echo "$CHR_DIR/$1.pid"; }
running() { [[ -f "$(pidfile "$1")" ]] && kill -0 "$(cat "$(pidfile "$1")")" 2>/dev/null; }

image() {
  # Imagen de CHR limpia, descargada una vez.
  if [[ ! -f "$CHR_DIR/chr.img" ]]; then
    local version="${CHR_VERSION:-}"
    [[ -n "$version" ]] || version="$(curl -fsS https://upgrade.mikrotik.com/routeros/NEWESTa7.stable | cut -d' ' -f1)"
    echo "Descargando CHR $version…"
    curl -fsSL -o "$CHR_DIR/chr.zip" "https://download.mikrotik.com/routeros/$version/chr-$version.img.zip"
    unzip -o -q "$CHR_DIR/chr.zip" -d "$CHR_DIR"
    mv "$CHR_DIR/chr-$version.img" "$CHR_DIR/chr.img"
    rm -f "$CHR_DIR/chr.zip"
  fi
}

boot() {  # boot <nombre> <puerto REST> <netdev LAN> <MAC base>
  local name=$1 port=$2 lan=$3 mac=$4
  command -v qemu-system-x86_64 >/dev/null || { echo "Falta qemu-system-x86_64 (paquete qemu-system-x86)." >&2; exit 1; }
  if running "$name"; then echo "$name ya está en marcha (REST en 127.0.0.1:$port)."; return; fi
  mkdir -p "$CHR_DIR"
  image
  [[ -f "$CHR_DIR/$name.img" ]] || cp "$CHR_DIR/chr.img" "$CHR_DIR/$name.img"
  local accel=(-accel tcg)
  [[ -w /dev/kvm && "${CHR_KVM:-1}" != 0 ]] && accel=(-enable-kvm)
  # ether1: red de usuario (gestión e Internet); ether2: LAN de la maqueta.
  qemu-system-x86_64 "${accel[@]}" -m 256 -smp 1 -display none -monitor none \
    -serial "file:$CHR_DIR/$name.log" -daemonize -pidfile "$(pidfile "$name")" \
    -drive "file=$CHR_DIR/$name.img,format=raw,if=virtio" \
    -netdev "user,id=wan,hostfwd=tcp:127.0.0.1:$port-:80" -device "virtio-net-pci,netdev=wan,mac=${mac}01" \
    -netdev "socket,id=lan,$lan" -device "virtio-net-pci,netdev=lan,mac=${mac}02" 2>&1 | grep -v "svm" >&2 || true
  echo -n "Arrancando $name"
  for _ in $(seq 1 150); do
    if curl -fs -m 2 -u admin: -o /dev/null "http://127.0.0.1:$port/rest/system/resource"; then
      echo; echo "$name listo: REST en http://127.0.0.1:$port/rest"; return
    fi
    echo -n "."; sleep 2
  done
  echo; echo "$name no responde; mira $CHR_DIR/$name.log" >&2; exit 1
}

run() {  # run <puerto REST> '<orden>'  (en el gateway, con CHR_PASSWORD)
  local body auth="admin:"
  [[ "$1" == "$CHR_REST_PORT" ]] && auth="admin:$CHR_PASSWORD"
  body="$(python3 -c 'import json,sys; print(json.dumps({"script": sys.argv[1], "as-string": ""}))' "$2")"
  local out
  out="$(curl -sS -u "$auth" -H 'content-type: application/json' -d "$body" "http://127.0.0.1:$1/rest/execute")"
  # La orden de alta aplica ya la configuración, que cambia la contraseña de admin: RouterOS
  # cierra la sesión que la ejecutaba. A partir de ahí, la contraseña va en CHR_PASSWORD.
  if [[ "$out" == *"Session closed"* ]]; then
    echo "Hecho. La contraseña de admin ha cambiado: es la que custodia ReMaKET (pásala en CHR_PASSWORD)."
    return
  fi
  python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(d.get("message") or d.get("detail")) if "error" in d else print(d.get("ret", ""))' <<<"$out"
}

stop() {
  for name in plc gateway; do
    if running "$name"; then kill "$(cat "$(pidfile "$name")")"; echo "$name parado."; fi
    rm -f "$(pidfile "$name")"
  done
}

case "${1:-start}" in
  start) boot gateway "$CHR_REST_PORT" "listen=127.0.0.1:$CHR_LAN_PORT" 52:54:00:aa:00: ;;
  lan)
    # Lo de la configuración de fábrica de un hEX (/system default-configuration) que choca o
    # convive con la de ReMaKET. Más una regla para las pruebas: su cortafuegos solo deja
    # gestionarlo desde la LAN, y el REST de este script entra por ether1 (desde 10.0.2.2).
    run "$CHR_REST_PORT" ':if ([:len [/interface bridge find where name="bridge"]] = 0) do={
  /interface bridge add name=bridge comment=defconf
  /interface bridge port add bridge=bridge interface=ether2 comment=defconf
  /ip address add address=192.168.88.1/24 interface=bridge comment=defconf
  /interface list add name=WAN comment=defconf
  /interface list add name=LAN comment=defconf
  /interface list member add list=LAN interface=bridge comment=defconf
  /interface list member add list=WAN interface=ether1 comment=defconf
  /ip pool add name=default-dhcp ranges=192.168.88.10-192.168.88.254
  /ip dhcp-server add name=defconf address-pool=default-dhcp interface=bridge disabled=no
  /ip dhcp-server network add address=192.168.88.0/24 gateway=192.168.88.1 dns-server=192.168.88.1 comment=defconf
  /ip dns set allow-remote-requests=yes
  /ip firewall nat add chain=srcnat out-interface-list=WAN ipsec-policy=out,none action=masquerade comment="defconf: masquerade"
  /ip firewall filter {
    add chain=input action=accept src-address=10.0.2.2 comment="pruebas: REST del equipo"
    add chain=input action=accept connection-state=established,related,untracked comment="defconf: accept established,related,untracked"
    add chain=input action=drop connection-state=invalid comment="defconf: drop invalid"
    add chain=input action=accept protocol=icmp comment="defconf: accept ICMP"
    add chain=input action=drop in-interface-list=!LAN comment="defconf: drop all not coming from LAN"
    add chain=forward action=fasttrack-connection connection-state=established,related comment="defconf: fasttrack"
    add chain=forward action=accept connection-state=established,related,untracked comment="defconf: accept established,related, untracked"
    add chain=forward action=drop connection-state=invalid comment="defconf: drop invalid"
    add chain=forward action=drop connection-nat-state=!dstnat in-interface-list=WAN comment="defconf: drop all from WAN not DSTNATed"
  }
}'
    echo "LAN del gateway: configuración de fábrica de un hEX (bridge con ether2 y 192.168.88.1/24, DHCP)" ;;
  plc)
    running gateway || { echo "Arranca antes el gateway: scripts/chr-dev.sh start" >&2; exit 1; }
    boot plc "$CHR_PLC_REST_PORT" "connect=127.0.0.1:$CHR_LAN_PORT" 52:54:00:bb:00:
    run "$CHR_PLC_REST_PORT" '/system identity set name=plc
:if ([:len [/ip address find where address="192.168.88.10/24"]] = 0) do={ /ip address add address=192.168.88.10/24 interface=ether2 }'
    echo "Equipo de la maqueta: 192.168.88.10 (sin puerta de enlace)" ;;
  exec)
    [[ $# -ge 2 ]] || { echo "Uso: $0 exec '<orden de RouterOS>'" >&2; exit 2; }
    running gateway || { echo "El gateway no está en marcha: scripts/chr-dev.sh start" >&2; exit 1; }
    run "$CHR_REST_PORT" "$2" ;;
  log) curl -fsS -u "admin:$CHR_PASSWORD" "$REST/log" | python3 -c 'import json,sys; [print(l["time"], l["topics"], l["message"]) for l in json.load(sys.stdin)[-20:]]' ;;
  stop) stop ;;
  reset) stop; rm -f "$CHR_DIR"/gateway.img "$CHR_DIR"/plc.img; echo "Discos borrados: arrancan de fábrica." ;;
  *) sed -n '2,14p' "$0" >&2; exit 2 ;;
esac
