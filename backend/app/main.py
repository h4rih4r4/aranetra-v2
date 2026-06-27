from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import health_router, investigations_router


from app.config import settings


def create_app() -> FastAPI:
    app = FastAPI(title="Aranetra API", version="0.9.1")
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(investigations_router)
    return app


app = create_app()
