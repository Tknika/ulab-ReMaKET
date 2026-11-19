"""Exporta el esquema OpenAPI de la API para generar los tipos del frontend.

No necesita el servidor en marcha ni base de datos: construye el esquema a
partir de la aplicación FastAPI. Lo usan `make contract` y `make check-contract`.

Ajuste sobre el esquema de FastAPI: en los esquemas que solo se usan en
respuestas, todos los campos se marcan como obligatorios. FastAPI siempre
serializa los valores por defecto, así que en una respuesta esos campos
siempre están presentes; sin el ajuste, el generador los declararía opcionales
(`campo?: tipo`) y el frontend tendría que comprobar `undefined` sin motivo.
En los esquemas de entrada se mantienen opcionales: el frontend puede omitirlos.

Uso:
    python export_openapi.py [fichero]     # por defecto, a la salida estándar
"""

from __future__ import annotations

import json
import sys
from typing import Any

from app.main import app


def _collect_refs(node: Any, schemas: dict[str, Any], found: set[str]) -> None:
    """Añade a `found` los esquemas referenciados desde `node`, recursivamente."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            name = ref.rsplit("/", 1)[-1]
            if name not in found:
                found.add(name)
                _collect_refs(schemas[name], schemas, found)
        for value in node.values():
            _collect_refs(value, schemas, found)
    elif isinstance(node, list):
        for value in node:
            _collect_refs(value, schemas, found)


def build_spec() -> dict[str, Any]:
    spec = app.openapi()
    schemas = spec.get("components", {}).get("schemas", {})

    used_in_requests: set[str] = set()
    used_in_responses: set[str] = set()
    for operations in spec.get("paths", {}).values():
        for operation in operations.values():
            _collect_refs(operation.get("requestBody", {}), schemas, used_in_requests)
            _collect_refs(operation.get("parameters", []), schemas, used_in_requests)
            _collect_refs(operation.get("responses", {}), schemas, used_in_responses)

    for name in sorted(used_in_responses - used_in_requests):
        properties = schemas[name].get("properties")
        if properties:
            schemas[name]["required"] = list(properties)

    return spec


def main() -> None:
    output = (
        json.dumps(build_spec(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as fh:
            fh.write(output)
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
