from fastapi import FastAPI

from app.api.routers import health_router, investigations_router


def create_app() -> FastAPI:
    app = FastAPI(title="Aranetra API", version="0.9.0")
    app.include_router(health_router)
    app.include_router(investigations_router)
    return app


app = create_app()
