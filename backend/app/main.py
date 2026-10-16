from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.exceptions import DomainError
from app.routers import (
    auth_router,
    mockups_router,
    reservations_router,
    server_hooks_router,
    training_centers_router,
    uploads_router,
    users_router,
)

app = FastAPI(
    title="Remaket API",
    version="1.0.0",
    description="Plataforma de gestión de reservas para maquetas industriales",
)


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
    """Traduce las excepciones de dominio a respuestas HTTP."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router,             prefix="/auth",             tags=["auth"])
app.include_router(users_router,            prefix="/users",            tags=["users"])
app.include_router(training_centers_router, prefix="/training-centers", tags=["training-centers"])
app.include_router(mockups_router,          prefix="/mockups",          tags=["mockups"])
app.include_router(reservations_router,     prefix="/reservations",     tags=["reservations"])
app.include_router(uploads_router,          prefix="/files",            tags=["files"])
app.include_router(server_hooks_router,     prefix="/server",           tags=["server-hooks"])


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok"}
