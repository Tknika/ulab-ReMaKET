"""Inicializa el almacenamiento S3 (Garage) que usa la aplicación.

Garage no se configura por variables de entorno: tras el primer arranque hay
que asignar el layout del clúster, importar la clave S3 de la aplicación,
crear el bucket y darle permisos a esa clave. Este script lo hace mediante la
API de administración de Garage (v2) y es idempotente: lo que ya existe se
deja como está, así que puede ejecutarse en cada arranque.

Se ejecuta como servicio de un solo uso (`storage-init`) en docker-compose.yml,
antes de que arranque la API.

Variables de entorno:
    GARAGE_ADMIN_URL    URL de la API de administración (p. ej. http://garage:3903)
    GARAGE_ADMIN_TOKEN  token de administración (el mismo que recibe Garage)
    GARAGE_CAPACITY     capacidad del nodo, p. ej. 10G (solo al crear el layout)
    S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET  (vía app.config.settings)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from app.config import settings

ADMIN_URL = os.environ.get("GARAGE_ADMIN_URL", "http://garage:3903").rstrip("/")
ADMIN_TOKEN = os.environ.get("GARAGE_ADMIN_TOKEN", "")
CAPACITY = os.environ.get("GARAGE_CAPACITY", "10G")

_UNITS = {"": 1, "K": 10**3, "M": 10**6, "G": 10**9, "T": 10**12}


class GarageError(RuntimeError):
    pass


def _parse_capacity(value: str) -> int:
    match = re.fullmatch(r"\s*(\d+)\s*([KMGT]?)B?\s*", value.upper())
    if not match:
        raise GarageError(f"GARAGE_CAPACITY no válida: {value!r} (ejemplo: 10G)")
    return int(match.group(1)) * _UNITS[match.group(2)]


def _call(endpoint: str, body: dict | None = None, **query: str) -> tuple[int, dict]:
    """Llama a un endpoint de la API de administración y devuelve (status, json)."""
    url = f"{ADMIN_URL}/v2/{endpoint}"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if data is not None else "GET",
        headers={"Authorization": f"Bearer {ADMIN_TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(payload)
        except json.JSONDecodeError:
            return exc.code, {"message": payload}


def _ok(endpoint: str, body: dict | None = None, **query: str) -> dict:
    status, payload = _call(endpoint, body, **query)
    if status != 200:
        raise GarageError(f"{endpoint} → HTTP {status}: {payload.get('message', payload)}")
    return payload


def wait_for_admin_api(timeout: float = 60) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        try:
            return _ok("GetClusterStatus")
        except (GarageError, OSError) as exc:
            if isinstance(exc, GarageError) and ("HTTP 401" in str(exc) or "HTTP 403" in str(exc)):
                raise GarageError("Token de administración rechazado: revisa GARAGE_ADMIN_TOKEN.") from exc
            if time.monotonic() > deadline:
                raise GarageError(f"La API de administración de Garage no responde: {exc}") from exc
            time.sleep(2)


def ensure_layout(status: dict) -> None:
    layout = _ok("GetClusterLayout")
    if layout.get("roles"):
        print(f"  layout: ya asignado (versión {layout['version']})")
        return
    node_id = status["nodes"][0]["id"]
    _ok(
        "UpdateClusterLayout",
        {"roles": [{"id": node_id, "zone": "dc1", "capacity": _parse_capacity(CAPACITY), "tags": []}]},
    )
    _ok("ApplyClusterLayout", {"version": layout["version"] + 1})
    print(f"  layout: asignado al nodo {node_id[:16]}… ({CAPACITY})")


def ensure_key() -> None:
    status, info = _call("GetKeyInfo", id=settings.s3_access_key, showSecretKey="true")
    if status == 200:
        if info.get("secretAccessKey") != settings.s3_secret_key:
            raise GarageError(
                f"La clave {settings.s3_access_key} ya existe en Garage con otro secreto: "
                "S3_SECRET_KEY no coincide con el que se importó."
            )
        print(f"  clave: {settings.s3_access_key} ya importada")
        return
    if status != 404:
        raise GarageError(f"GetKeyInfo → HTTP {status}: {info.get('message', info)}")
    _ok(
        "ImportKey",
        {
            "accessKeyId": settings.s3_access_key,
            "secretAccessKey": settings.s3_secret_key,
            "name": "remaket-app",
        },
    )
    print(f"  clave: {settings.s3_access_key} importada")


def ensure_bucket() -> str:
    status, info = _call("GetBucketInfo", globalAlias=settings.s3_bucket)
    if status == 200:
        print(f"  bucket: '{settings.s3_bucket}' ya existe")
        return info["id"]
    if status != 404:
        raise GarageError(f"GetBucketInfo → HTTP {status}: {info.get('message', info)}")
    created = _ok("CreateBucket", {"globalAlias": settings.s3_bucket})
    print(f"  bucket: '{settings.s3_bucket}' creado")
    return created["id"]


def ensure_permissions(bucket_id: str) -> None:
    _ok(
        "AllowBucketKey",
        {
            "bucketId": bucket_id,
            "accessKeyId": settings.s3_access_key,
            "permissions": {"read": True, "write": True, "owner": True},
        },
    )
    print("  permisos: lectura, escritura y owner para la clave de la aplicación")


def main() -> int:
    missing = [
        name
        for name, value in (
            ("GARAGE_ADMIN_TOKEN", ADMIN_TOKEN),
            ("S3_ACCESS_KEY", settings.s3_access_key),
            ("S3_SECRET_KEY", settings.s3_secret_key),
        )
        if not value
    ]
    if missing:
        print(f"✗ Falta {', '.join(missing)} (los genera `make env` o scripts/init-env.sh).", file=sys.stderr)
        return 1
    print(f"Inicializando Garage en {ADMIN_URL}")
    try:
        status = wait_for_admin_api()
        ensure_layout(status)
        ensure_key()
        bucket_id = ensure_bucket()
        ensure_permissions(bucket_id)
    except GarageError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    print("✓ Almacenamiento listo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
