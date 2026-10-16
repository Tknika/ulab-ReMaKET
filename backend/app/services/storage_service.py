"""Servicio de almacenamiento de archivos (MinIO).

Concentra la validación de tipo/tamaño, la gestión del bucket y el acceso a
MinIO. El router `uploads.py` queda como capa fina de HTTP.

Tipos permitidos:
  - imágenes: image/jpeg, image/png, image/webp, image/svg+xml → carpeta "images/"
  - PDFs:     application/pdf                                  → carpeta "docs/"

Tamaño máximo: configurable con MAX_UPLOAD_SIZE_MB en .env (por defecto 50 MB).
"""

import io
import json
import mimetypes
import uuid
from collections.abc import Iterator

from minio import Minio
from minio.error import S3Error

from app.config import settings
from app.exceptions import (
    NotFoundError,
    PayloadTooLargeError,
    StorageError,
    UnsupportedMediaTypeError,
)

# ── Tipos MIME permitidos ─────────────────────────────────────────────────────

IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
PDF_MIMES = {"application/pdf"}
ALLOWED_MIMES = IMAGE_MIMES | PDF_MIMES

_EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "application/pdf": ".pdf",
}

_NOT_FOUND_S3_CODES = {"NoSuchKey", "NoSuchBucket", "NoSuchObject"}


def max_upload_bytes() -> int:
    return settings.max_upload_size_mb * 1024 * 1024


# ── Cliente MinIO (singleton perezoso con failover de endpoints) ──────────────

_minio_client: Minio | None = None
_minio_endpoint: str | None = None


def _create_minio(endpoint: str) -> Minio:
    return Minio(
        f"{endpoint}:{settings.minio_port}",
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=False,
    )


def _candidate_endpoints() -> list[str]:
    candidates = [
        _minio_endpoint,
        settings.minio_endpoint,
        "minio",
        "host.docker.internal",
        "localhost",
    ]

    seen: set[str] = set()
    ordered: list[str] = []
    for endpoint in candidates:
        if not endpoint or endpoint in seen:
            continue
        seen.add(endpoint)
        ordered.append(endpoint)
    return ordered


def _run_minio_operation(operation):
    """Ejecuta una operación probando los endpoints candidatos en orden."""
    global _minio_client, _minio_endpoint

    last_error: Exception | None = None
    for endpoint in _candidate_endpoints():
        client = (
            _minio_client
            if endpoint == _minio_endpoint and _minio_client is not None
            else _create_minio(endpoint)
        )
        try:
            result = operation(client)
            _minio_client = client
            _minio_endpoint = endpoint
            return result
        except Exception as exc:  # noqa: BLE001 - se propaga el último error
            last_error = exc

    raise StorageError("No se pudo conectar con el almacenamiento de archivos.") from last_error


def _ensure_bucket(client: Minio) -> None:
    """Crea el bucket con política de lectura pública si no existe."""
    bucket = settings.minio_bucket
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{bucket}/*"],
                }
            ],
        }
        client.set_bucket_policy(bucket, json.dumps(policy))


# ── Validación ────────────────────────────────────────────────────────────────


def resolve_content_type(filename: str | None, content_type: str | None) -> str:
    """Normaliza el MIME: si viene vacío o genérico, lo deduce del nombre."""
    resolved = content_type or ""
    if not resolved or resolved == "application/octet-stream":
        guessed, _ = mimetypes.guess_type(filename or "")
        resolved = guessed or resolved
    return resolved


def validate_upload(content_type: str, size: int) -> None:
    """Valida tipo MIME y tamaño, lanzando errores de dominio si no son válidos."""
    if content_type not in ALLOWED_MIMES:
        raise UnsupportedMediaTypeError(
            f"Tipo de archivo no permitido: {content_type}. "
            "Se aceptan imágenes (JPEG, PNG, WebP, SVG) y PDF."
        )
    if size > max_upload_bytes():
        raise PayloadTooLargeError(
            f"El archivo supera el tamaño máximo permitido "
            f"({settings.max_upload_size_mb} MB)."
        )


def build_object_name(content_type: str) -> str:
    """Genera la ruta del objeto en el bucket según el tipo de archivo."""
    folder = "images" if content_type in IMAGE_MIMES else "docs"
    ext = _EXT_BY_MIME.get(content_type, "")
    return f"{folder}/{uuid.uuid4().hex}{ext}"


# ── Operaciones ───────────────────────────────────────────────────────────────


def upload_bytes(data: bytes, content_type: str) -> str:
    """Sube los bytes al bucket y devuelve el nombre del objeto creado."""
    object_name = build_object_name(content_type)

    def _upload(client: Minio) -> None:
        _ensure_bucket(client)
        client.put_object(
            bucket_name=settings.minio_bucket,
            object_name=object_name,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    try:
        _run_minio_operation(_upload)
    except S3Error as exc:
        raise StorageError(f"Error al subir el archivo: {exc}") from exc

    return object_name


def open_object(object_path: str):
    """Abre un objeto del bucket para su descarga."""

    def _download(client: Minio):
        _ensure_bucket(client)
        return client.get_object(settings.minio_bucket, object_path)

    try:
        return _run_minio_operation(_download)
    except S3Error as exc:
        if exc.code in _NOT_FOUND_S3_CODES:
            raise NotFoundError("Archivo no encontrado.") from exc
        raise StorageError("No se pudo recuperar el archivo.") from exc


def stream_chunks(response, chunk_size: int = 32 * 1024) -> Iterator[bytes]:
    """Itera el contenido de una respuesta MinIO cerrando la conexión al final."""
    try:
        yield from response.stream(chunk_size)
    finally:
        response.close()
        response.release_conn()


def guess_media_type(object_path: str, headers: dict | None = None) -> str:
    """Determina el Content-Type de un objeto descargado."""
    header_value = (headers or {}).get("Content-Type")
    return (
        header_value
        or mimetypes.guess_type(object_path)[0]
        or "application/octet-stream"
    )
