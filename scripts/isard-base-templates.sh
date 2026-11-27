#!/usr/bin/env bash
#
# Prepara plantillas base de IsardVDI para el profesorado de ReMaKET:
# descarga el escritorio del repositorio de IsardVDI, lo convierte en plantilla
# y la comparte con la categoría de ReMaKET. Ver backend/isard_base_templates.py.
#
# Lo ejecuta un administrador de IsardVDI, una vez. Usa la conexión de isard.env
# (dentro del contenedor de isard-worker) y pide la contraseña de administrador en el
# momento; no se guarda.
#
# Uso:
#   scripts/isard-base-templates.sh --list
#   scripts/isard-base-templates.sh "Ubuntu Desktop 26.04 LTS - GNOME" "IsardVDI test desktop"
#
# Variables: COMPOSE (por defecto «docker compose»; p. ej. con -p/-f del stack de desarrollo).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
read -r -a compose <<< "${COMPOSE:-docker compose}"
flags=(--rm --no-deps)
[ -t 0 ] && flags+=(-it)                                     # pide la contraseña si hay terminal
[ -n "${ISARD_ADMIN_PASSWORD:-}" ] && flags+=(-e ISARD_ADMIN_PASSWORD)
exec "${compose[@]}" run "${flags[@]}" isard-worker python isard_base_templates.py "$@"
