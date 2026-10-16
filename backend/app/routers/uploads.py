"""Endpoints de subida y descarga de archivos.

La lógica de almacenamiento (MinIO, validación, bucket) vive en
`app.services.storage_service`; aquí solo se traduce a HTTP.
"""

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.auth.guards import get_current_user
from app.models import User
from app.services import storage_service

router = APIRouter()


@router.post(
    "/upload",
    summary="Upload an image or PDF",
    response_description="Public URL of the uploaded file",
)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
) -> dict:
    """Acepta imágenes (JPEG/PNG/WebP/SVG) o PDF y devuelve su URL pública.

    Requiere autenticación (cualquier rol).
    """
    content_type = storage_service.resolve_content_type(file.filename, file.content_type)
    data = await file.read()
    storage_service.validate_upload(content_type, len(data))

    object_name = storage_service.upload_bytes(data, content_type)
    return {"url": str(request.url_for("get_uploaded_file", object_path=object_name))}


@router.get("/{object_path:path}", name="get_uploaded_file")
async def get_uploaded_file(object_path: str) -> StreamingResponse:
    response = storage_service.open_object(object_path)
    media_type = storage_service.guess_media_type(object_path, response.headers)
    return StreamingResponse(
        storage_service.stream_chunks(response), media_type=media_type
    )
