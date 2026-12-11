from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.training_centers import router as training_centers_router
from app.routers.mockups import router as mockups_router
from app.routers.reservations import router as reservations_router
from app.routers.uploads import router as uploads_router
from app.routers.server_hooks import router as server_hooks_router
from app.routers.gateways import router as gateways_router
from app.routers.events import router as events_router

__all__ = [
    "auth_router",
    "users_router",
    "training_centers_router",
    "mockups_router",
    "reservations_router",
    "uploads_router",
    "server_hooks_router",
    "gateways_router",
    "events_router",
]
