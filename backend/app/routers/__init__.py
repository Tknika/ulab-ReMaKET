from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.backups import router as backups_router
from app.routers.events import router as events_router
from app.routers.gateways import router as gateways_router
from app.routers.mockups import router as mockups_router
from app.routers.reservations import router as reservations_router
from app.routers.training_centers import router as training_centers_router
from app.routers.uploads import router as uploads_router
from app.routers.users import router as users_router

__all__ = [
    "admin_router",
    "auth_router",
    "backups_router",
    "events_router",
    "gateways_router",
    "mockups_router",
    "reservations_router",
    "training_centers_router",
    "uploads_router",
    "users_router",
]
