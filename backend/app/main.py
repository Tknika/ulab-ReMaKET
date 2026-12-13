import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.event_hub import hub
from app.exceptions import DomainError
from app.integrations.isard import get_isard_settings
from app.routers import (
    auth_router,
    backups_router,
    admin_router,
    events_router,
    mockups_router,
    reservations_router,
    gateways_router,
    training_centers_router,
    uploads_router,
    users_router,
)

# Las credenciales de IsardVDI solo deben llegar al worker (isard.env): la API
# lee el catálogo de la base de datos y nunca habla con IsardVDI.
_isard = get_isard_settings()
if _isard.password.get_secret_value() or _isard.password_private_key.get_secret_value():
    logging.getLogger("remaket.api").warning(
        "La API ha recibido ISARD_PASSWORD o ISARD_PASSWORD_PRIVATE_KEY: las "
        "credenciales de IsardVDI deben ir solo en isard.env, que carga el worker."
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Eventos en tiempo real: los streams abiertos se cierran al recibir la
    # señal de apagado, y la escucha de PostgreSQL al terminar.
    hub.close_streams_on_exit()
    yield
    await hub.stop()


app = FastAPI(
    lifespan=lifespan,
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
app.include_router(gateways_router,         prefix="/gateways",         tags=["gateways"])
app.include_router(events_router,           prefix="/events",           tags=["events"])
app.include_router(backups_router,          prefix="/backups",          tags=["backups"])
app.include_router(admin_router,            prefix="/admin",            tags=["admin"])


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "version": settings.remaket_version}
