from .auth import auth_router, users_router
from .health import router as health_router
from .investigations import router as investigations_router

__all__ = ["health_router", "investigations_router", "auth_router", "users_router"]
