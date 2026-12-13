"""Servicio de almacenamiento de archivos (S3 / Garage).

Concentra la validación de tipo/tamaño, la gestión del bucket y el acceso a
S3. El router `uploads.py` queda como capa fina de HTTP.

Tipos permitidos:
  - imágenes: image/jpeg, image/png, image/webp, image/svg+xml → carpeta "images/"
  - PDFs:     application/pdf                                  → carpeta "docs/"

Tamaño máximo: configurable con MAX_UPLOAD_SIZE_MB en .env (por defecto 50 MB).
"""

import io
import mimetypes
import uuid
from collections.abc import Iterator

from minio import Minio
from minio.error import S3Error

from app.config import settings
from app.exceptions import (
    NotFoundError,
    PayloadTooLargeError,
    ServiceUnavailableError,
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


# ── Cliente S3 (singleton perezoso con failover de endpoints) ──────────────

_client: Minio | None = None
_client_endpoint: str | None = None


def _create_client(endpoint: str) -> Minio:
    return Minio(
        f"{endpoint}:{settings.s3_port}",
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        secure=False,
        region=settings.s3_region,
    )


def _candidate_endpoints() -> list[str]:
    candidates = [
        _client_endpoint,
        settings.s3_endpoint,
        "garage",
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


def _check_credentials() -> None:
    """Sin las claves S3, Minio haría peticiones anónimas que Garage rechaza sin más detalle."""
    missing = [
        name
        for name, value in (("S3_ACCESS_KEY", settings.s3_access_key), ("S3_SECRET_KEY", settings.s3_secret_key))
        if not value
    ]
    if missing:
        raise ServiceUnavailableError(
            f"Falta {' y '.join(missing)}: sin ellas no se puede acceder al almacenamiento de archivos"
        )


def _run_storage_operation(operation):
    """Ejecuta una operación probando los endpoints candidatos en orden."""
    global _client, _client_endpoint

    _check_credentials()
    last_error: Exception | None = None
    for endpoint in _candidate_endpoints():
        client = (
            _client
            if endpoint == _client_endpoint and _client is not None
            else _create_client(endpoint)
        )
        try:
            result = operation(client)
            _client = client
            _client_endpoint = endpoint
            return result
        except S3Error:
            # El servidor respondió: no tiene sentido probar otros endpoints.
            _client = client
            _client_endpoint = endpoint
            raise
        except Exception as exc:  # noqa: BLE001 - se propaga el último error
            last_error = exc

    raise StorageError("No se pudo conectar con el almacenamiento de archivos.") from last_error


def _ensure_bucket(client: Minio) -> None:
    """Comprueba que el bucket existe; lo crea si no (privado, sin política pública)."""
    bucket = settings.s3_bucket
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)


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
            bucket_name=settings.s3_bucket,
            object_name=object_name,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    try:
        _run_storage_operation(_upload)
    except S3Error as exc:
        raise StorageError(f"Error al subir el archivo: {exc}") from exc

    return object_name


def open_object(object_path: str):
    """Abre un objeto del bucket para su descarga."""

    def _download(client: Minio):
        _ensure_bucket(client)
        return client.get_object(settings.s3_bucket, object_path)

    try:
        return _run_storage_operation(_download)
    except S3Error as exc:
        if exc.code in _NOT_FOUND_S3_CODES:
            raise NotFoundError("Archivo no encontrado.") from exc
        raise StorageError("No se pudo recuperar el archivo.") from exc


def stream_chunks(response, chunk_size: int = 32 * 1024) -> Iterator[bytes]:
    """Itera el contenido de una respuesta S3 cerrando la conexión al final."""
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
