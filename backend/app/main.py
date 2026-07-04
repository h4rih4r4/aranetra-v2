"""Aranetra FastAPI application factory.

Epic 12 additions (ADR-014):
- SecurityHeadersMiddleware on every response.
- GlobalExceptionBoundaryMiddleware catching all unhandled exceptions.
- auth_router (/auth/*) and users_router (/users/*) registered.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.middleware import GlobalExceptionBoundaryMiddleware, SecurityHeadersMiddleware
from app.api.routers import auth_router, health_router, investigations_router, users_router
from app.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    if settings.WAZUH_ENABLED:
        try:
            from app.api.services.wazuh_ingestion_service import WazuhIngestionService
            from app.integrations.wazuh.checkpoint import CheckpointStore
            from app.integrations.wazuh.client import WazuhIndexerClient
            from app.integrations.wazuh.normalizer import WazuhAlertNormalizer
            from app.integrations.wazuh.poller import WazuhPoller
            from app.integrations.wazuh.scheduler import PollScheduler

            client = WazuhIndexerClient()
            normalizer = WazuhAlertNormalizer()
            checkpoint = CheckpointStore(settings.WAZUH_CHECKPOINT_FILE)
            ingestion_service = WazuhIngestionService()

            # Query only rule IDs supported by EvidenceExtractorFactory.
            # match_all would retrieve ~100k alerts and skip all of them.
            _SUPPORTED_RULE_IDS = [
                # Process creation (Sysmon 1, Auditd)
                "61603", "92651", "80792",
                # Network connection (Sysmon 3, Suricata)
                "61605", "86601", "86602",
                # File integrity (Syscheck, Sysmon 11)
                "61613",
                # Registry (Sysmon 12/13/14)
                "61614", "61615", "61616",
                # Authentication (PAM, SSH, Windows Logon)
                "5503", "5504", "5710", "5712", "5715", "5716", "60106", "60122",
                # DNS (Sysmon 22)
                "61622",
            ]
            _supported_query = {"terms": {"rule.id": _SUPPORTED_RULE_IDS}}

            poller = WazuhPoller(
                client=client,
                normalizer=normalizer,
                checkpoint=checkpoint,
                on_evidence=ingestion_service,
                batch_size=settings.WAZUH_PAGE_SIZE,
                query=_supported_query,
            )

            scheduler = PollScheduler(
                poller=poller,
                interval_seconds=settings.WAZUH_POLL_INTERVAL,
                lock_file_path=settings.WAZUH_LOCK_FILE,
            )
            app.state.wazuh_scheduler = scheduler
            scheduler.start()
            logger.info("Wazuh background poller started successfully.")
        except Exception as exc:
            logger.exception("Failed to start Wazuh background poller: %s", exc)

    yield

    # Shutdown
    scheduler = getattr(app.state, "wazuh_scheduler", None)
    if scheduler:
        logger.info("Stopping Wazuh background poller...")
        try:
            scheduler.stop()
            logger.info("Wazuh background poller stopped.")
        except Exception as exc:
            logger.error("Failed to stop Wazuh background poller cleanly: %s", exc)


def create_app() -> FastAPI:
    app = FastAPI(title="Aranetra API", version="1.2.0", lifespan=lifespan)

    # ── Middleware stack (outermost first) ────────────────────────────────
    # Note: Starlette applies middleware in reverse-registration order;
    # GlobalExceptionBoundary must be added last so it wraps everything.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(GlobalExceptionBoundaryMiddleware)

    # ── Routers ───────────────────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(investigations_router)

    return app


app = create_app()
