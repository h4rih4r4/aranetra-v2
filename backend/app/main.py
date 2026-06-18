from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import health_router, investigations_router


def create_app() -> FastAPI:
    app = FastAPI(title="Aranetra API", version="0.9.1")
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Allows all origins for development
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(investigations_router)
    return app


app = create_app()
