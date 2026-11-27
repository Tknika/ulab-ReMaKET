"""Plantillas base de IsardVDI para el profesorado de ReMaKET.

Un profesor recién creado no tiene ninguna plantilla de la que partir: necesita
al menos un sistema operativo base para crear su escritorio, instalar el
software de la maqueta y convertirlo en la plantilla de la maqueta.

Este script lo deja preparado. Lo ejecuta **un administrador de IsardVDI**, una
vez (las descargas solo están al alcance de un administrador de la plataforma;
el worker, que es Manager de su categoría, no puede hacerlo):

1. descarga del repositorio de IsardVDI (*Downloads*) el escritorio indicado,
   si aún no se ha descargado;
2. lo convierte en una plantilla con el mismo nombre, si aún no existe;
3. comparte esa plantilla con la categoría de ReMaKET (``ISARD_CATEGORY_ID``),
   sin quitar lo que ya tuviera compartido.

Es idempotente: se puede repetir sin efectos. La contraseña del administrador
se pide en el momento (o se lee de ``ISARD_ADMIN_PASSWORD``) y no se guarda.

Uso (desde la raíz del repositorio)::

    scripts/isard-base-templates.sh --list
    scripts/isard-base-templates.sh "Ubuntu Desktop 26.04 LTS - GNOME"
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import time
from typing import Any

import httpx

from app.integrations.isard import get_isard_settings

DEFAULT_TEMPLATES = ("Ubuntu Desktop 26.04 LTS - GNOME",)
_READY = ("Stopped", "Downloaded")


class BaseTemplateError(Exception):
    pass


class IsardAdmin:
    """Llamadas a IsardVDI como administrador de la plataforma."""

    def __init__(self, base_url: str, verify: bool | str, *, transport=None) -> None:
        self.http = httpx.Client(
            base_url=base_url.rstrip("/"), verify=verify, timeout=60, transport=transport
        )
        self.token = ""

    def login(self, username: str, password: str) -> None:
        response = self.http.post(
            "/authentication/login",
            params={"provider": "form", "category_id": "default"},
            files={"username": (None, username), "password": (None, password)},
        )
        if response.status_code != 200:
            raise BaseTemplateError(f"IsardVDI rechazó el login del administrador ({response.status_code})")
        self.token = response.text.strip().strip('"')

    def call(self, method: str, path: str, body: Any = None) -> Any:
        response = self.http.request(
            method, f"/api/v4{path}", json=body, headers={"Authorization": f"Bearer {self.token}"}
        )
        if response.status_code >= 400:
            raise BaseTemplateError(f"{method} {path} → {response.status_code}: {response.text[:200]}")
        return response.json() if response.content else None


def list_downloads(admin: IsardAdmin) -> list[dict]:
    return admin.call("GET", "/admin/items/downloads/domains")


def _download(admin: IsardAdmin, name: str, *, wait_seconds: int, poll: float, log) -> dict:
    item = next((d for d in list_downloads(admin) if d.get("name") == name), None)
    if item is None:
        raise BaseTemplateError(f"No hay ninguna descarga llamada «{name}» (usa --list)")
    if item.get("status") in _READY:
        log(f"  · ya descargada: {name}")
        return item
    if item.get("status") == "Available":
        log(f"  · descargando: {name} (puede tardar varios minutos)")
        # IsardVDI espera la ficha completa de la descarga, tal como la lista.
        admin.call("POST", f"/admin/item/downloads/download/domains/{item['id']}", item)
    deadline = time.monotonic() + wait_seconds
    while True:
        item = next(d for d in list_downloads(admin) if d["id"] == item["id"])
        if item.get("status") in _READY:
            log(f"  · descarga completada: {name}")
            return item
        if item.get("status") in ("Failed", "DownloadFailed"):
            raise BaseTemplateError(f"La descarga de «{name}» ha fallado")
        if time.monotonic() > deadline:
            raise BaseTemplateError(f"La descarga de «{name}» no ha terminado a tiempo; vuelve a ejecutar el script")
        time.sleep(poll)


def _template(admin: IsardAdmin, name: str, desktop_id: str, *, wait_seconds: int, poll: float, log) -> str:
    existing = next((t for t in admin.call("GET", "/admin/items/templates") if t.get("name") == name), None)
    if existing is not None:
        log(f"  · la plantilla ya existe: {name}")
        return existing["id"]
    log(f"  · creando la plantilla: {name}")
    created = admin.call("POST", "/item/template", {
        "desktop_id": desktop_id,
        "name": name,
        "description": "Plantilla base para el profesorado de ReMaKET",
        "allowed": {"roles": False, "categories": False, "groups": False, "users": False},
        "enabled": True,
    })
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if any(t.get("id") == created["id"] for t in admin.call("GET", "/admin/items/templates")):
            return created["id"]
        time.sleep(poll)
    raise BaseTemplateError(f"La plantilla «{name}» no aparece; revisa IsardVDI")


def _ids(value: Any) -> Any:
    """IsardVDI lista lo compartido como fichas ({id, name…}); al guardar quiere ids."""
    if isinstance(value, list):
        return [item["id"] if isinstance(item, dict) else item for item in value]
    return value


def _share(admin: IsardAdmin, template_id: str, category_id: str, log) -> None:
    table = admin.call("POST", "/item/allowed/table/domains", {"id": template_id})
    allowed = {key: _ids(table.get(key, False)) for key in ("roles", "categories", "groups", "users")}
    categories = allowed["categories"]
    # En IsardVDI, una lista vacía significa «todas las categorías».
    if categories == [] or (isinstance(categories, list) and category_id in categories):
        log("  · ya está compartida con la categoría de ReMaKET")
        return
    allowed["categories"] = [*(categories or []), category_id]
    admin.call("POST", "/item/allowed/update/domains", {"id": template_id, "allowed": allowed})
    log("  · compartida con la categoría de ReMaKET")


def ensure_base_template(
    admin: IsardAdmin, name: str, category_id: str, *, wait_seconds: int = 3600, poll: float = 10,
    log=print,
) -> str:
    log(f"▸ {name}")
    item = _download(admin, name, wait_seconds=wait_seconds, poll=poll, log=log)
    template_id = _template(admin, name, item["id"], wait_seconds=600, poll=poll, log=log)
    _share(admin, template_id, category_id, log)
    return template_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepara plantillas base de IsardVDI para ReMaKET.")
    parser.add_argument("names", nargs="*", help=f"Descargas a preparar (por defecto: {DEFAULT_TEMPLATES[0]})")
    parser.add_argument("--list", action="store_true", help="Lista las descargas disponibles y sale")
    parser.add_argument("--admin-user", default="admin", help="Administrador de IsardVDI (por defecto: admin)")
    args = parser.parse_args(argv)

    settings = get_isard_settings()
    if not settings.base_url or not settings.category_id:
        print("✗ Falta ISARD_BASE_URL o ISARD_CATEGORY_ID (isard.env).", file=sys.stderr)
        return 2
    password = os.environ.get("ISARD_ADMIN_PASSWORD") or getpass.getpass(
        f"Contraseña de «{args.admin_user}» en IsardVDI: "
    )
    admin = IsardAdmin(settings.base_url, settings.ca_bundle or settings.verify_tls)
    try:
        admin.login(args.admin_user, password)
        if args.list:
            for d in sorted(list_downloads(admin), key=lambda d: d.get("name") or ""):
                print(f"{d.get('status', '?'):>10}  {d.get('name')}")
            return 0
        for name in args.names or DEFAULT_TEMPLATES:
            ensure_base_template(admin, name, settings.category_id)
    except BaseTemplateError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    print("✓ Plantillas base listas. El profesorado ya puede crear escritorios a partir de ellas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
