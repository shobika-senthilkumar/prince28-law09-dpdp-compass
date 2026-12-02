from fastapi import FastAPI

from dpdpcompass.api.middleware import request_middleware
from dpdpcompass.api.routes.chat import router as chat_router
from dpdpcompass.api.routes.documents import router as documents_router
from dpdpcompass.api.routes.health import router as health_router
from dpdpcompass.api.routes.ingest import router as ingest_router
from dpdpcompass.api.routes.llm import router as llm_router
from dpdpcompass.config import get_settings
from dpdpcompass.logging_setup import setup_logging


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    setup_logging(settings.log_level)

    app = FastAPI(
        title="DPDP Compass",
        description="AI-powered compliance guidance for India's DPDP framework.",
        version="0.1.0",
    )

    app.middleware("http")(request_middleware)

    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(documents_router)
    app.include_router(chat_router)
    app.include_router(llm_router)

    return app


app = create_app()
