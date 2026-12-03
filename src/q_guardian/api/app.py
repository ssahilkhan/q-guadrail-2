"""FastAPI application factory for Q-Guardian.

Creates and configures the FastAPI application with all middleware,
exception handlers, routes, and lifecycle events.
"""

from __future__ import annotations

import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from q_guardian.api.metrics import render_metrics
from q_guardian.api.services.analysis import get_analysis_service
from q_guardian.api.v1.endpoints.auth import router as auth_router
from q_guardian.api.v1.router import api_v1_router, public_router
from q_guardian.config.settings import get_settings, is_production_environment
from q_guardian.core.constants import API_V1_PREFIX, APP_DESCRIPTION, APP_TITLE, APP_VERSION
from q_guardian.database.client import get_db_client
from q_guardian.database.health import check_database_health
from q_guardian.exceptions.handlers import register_exception_handlers
from q_guardian.logging.config import setup_logging
from q_guardian.middleware.correlation import CorrelationIDMiddleware
from q_guardian.middleware.exception import ExceptionLoggingMiddleware
from q_guardian.middleware.rate_limit import RateLimitMiddleware
from q_guardian.middleware.timing import ResponseTimingMiddleware
from q_guardian.secret_management.wiring import (
    build_secret_manager,
    close_secret_manager,
    set_secret_manager,
)
from q_guardian.security.auth import ensure_production_secret, reset_auth_singletons
from q_guardian.security.cors import get_cors_middleware
from q_guardian.security.headers import SecurityHeadersMiddleware
from q_guardian.security.http_auth import validate_route_permissions

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

logger = structlog.get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown events.

    On startup:
    - Configures logging
    - Installs the secret manager and, in production, checks required secrets
    - Connects to MongoDB
    - Logs application readiness

    On shutdown:
    - Disconnects from MongoDB
    - Drops auth singletons and closes the secret manager
    - Logs shutdown

    Args:
        app: The FastAPI application instance.

    Yields:
        None during the application lifecycle.

    Raises:
        SecretConfigurationError: The provider selection or a required
            production secret is missing.
        SecurityError: The production signing secret is a known placeholder.
    """
    settings = get_settings()
    setup_logging(
        log_level=settings.app.log_level,
        log_dir=settings.app.log_dir,
        log_format=settings.logging.format,
    )

    logger.info(
        "application_starting",
        name=settings.app.name,
        version=settings.app.version,
        environment=settings.app.environment.value,
    )

    secret_manager = build_secret_manager()
    set_secret_manager(secret_manager)
    try:
        if is_production_environment():
            # Outside the MongoDB try block: a misconfigured production must not start.
            secret_manager.require([("SECRET_KEY", "auth.jwt"), ("MONGODB_URL", "database.mongo")])
            signing_secret = secret_manager.get("SECRET_KEY", consumer="auth.jwt")
            ensure_production_secret(signing_secret.value.get_secret_value())
            metrics_token = os.environ.get("QGUARDIAN_METRICS_TOKEN", "")
            if metrics_token:
                # Unset keeps /metrics disabled; a set token must be a real secret.
                ensure_production_secret(metrics_token, name="QGUARDIAN_METRICS_TOKEN")

        db_client = get_db_client()
        try:
            await db_client.connect()
            from q_guardian.database.repositories.api_keys import (
                build_default_api_key_repository,
            )
            from q_guardian.database.repositories.user_repository import (
                build_default_user_repository,
            )
            from q_guardian.security.token_blocklist import default_token_blocklist_service

            await get_analysis_service().history_repository.ensure_indexes()
            await build_default_user_repository().ensure_indexes()
            await default_token_blocklist_service().repository.ensure_indexes()
            await run_in_threadpool(build_default_api_key_repository().ensure_indexes)
        except Exception as e:
            # The message can quote the connection string, so log the type only.
            logger.warning("mongodb_connection_failed", error_type=type(e).__name__)

        logger.info(
            "application_started",
            name=settings.app.name,
            version=settings.app.version,
        )

        try:
            yield
        finally:
            logger.info("application_shutting_down")
            await db_client.disconnect()
    finally:
        reset_auth_singletons()
        close_secret_manager()
    logger.info("application_shutdown_complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    This is the application factory function. It assembles all
    components: middleware, routes, exception handlers, and lifecycle.

    Returns:
        Configured FastAPI application instance.
    """
    get_settings()

    app = FastAPI(
        title=APP_TITLE,
        description=APP_DESCRIPTION,
        version=APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    _register_middleware(app)
    register_exception_handlers(app)
    _register_routes(app)
    validate_route_permissions(app)

    return app


def _register_middleware(app: FastAPI) -> None:
    """Register all middleware on the application in correct order.

    Middleware executes in reverse registration order, so the first
    registered middleware wraps the outermost layer.

    Args:
        app: The FastAPI application instance.
    """
    settings = get_settings()

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.allowed_hosts.hosts,
    )

    get_cors_middleware(app)

    # Registered before SecurityHeaders so 429 responses still flow back
    # out through the security-header middleware.
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(ExceptionLoggingMiddleware)
    app.add_middleware(CorrelationIDMiddleware)
    # Outermost so its scope view receives the router's ``route`` mutation.
    app.add_middleware(ResponseTimingMiddleware)


def _register_routes(app: FastAPI) -> None:
    """Register all API routes on the application.

    Args:
        app: The FastAPI application instance.
    """
    settings = get_settings()

    @app.get("/", tags=["Root"])
    async def root() -> dict[str, str]:
        """Root endpoint providing basic application information.

        Returns:
            Dictionary with application name and documentation links.
        """
        return {
            "application": settings.app.name,
            "version": settings.app.version,
            "docs": "/docs",
            "redoc": "/redoc",
            "health": "/api/v1/health",
        }

    app.include_router(api_v1_router, prefix=API_V1_PREFIX)
    app.include_router(public_router, prefix=API_V1_PREFIX)
    app.include_router(auth_router, prefix=f"{API_V1_PREFIX}/auth", tags=["auth"])

    @app.get("/metrics", include_in_schema=False, tags=["Ops"])
    async def metrics(request: Request) -> PlainTextResponse:
        """Expose operational metrics in Prometheus text format.

        ``QGUARDIAN_METRICS_TOKEN`` must be set: a matching bearer token is required
        in all environments. In production an example or weak token disables the
        endpoint (startup already refuses one; this covers a token changed later).
        """
        token = os.environ.get("QGUARDIAN_METRICS_TOKEN", "")
        if not token:
            return PlainTextResponse(
                "metrics disabled: set QGUARDIAN_METRICS_TOKEN", status_code=403
            )
        if is_production_environment():
            from q_guardian.security.secret_policy import production_secret_problem

            if production_secret_problem(token, name="QGUARDIAN_METRICS_TOKEN") is not None:
                return PlainTextResponse(
                    "metrics disabled: QGUARDIAN_METRICS_TOKEN is not a secure value",
                    status_code=403,
                )
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
            return PlainTextResponse(
                "unauthorized", status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )
        db_health = await check_database_health()
        return PlainTextResponse(
            render_metrics(database_ready=db_health["status"] == "healthy"),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    _register_ui(app)


def _register_ui(app: FastAPI) -> None:
    """Mount the console static UI.

    The console is a dependency-free single-page app (HTML/CSS/JS) shipped
    as package data and served by the same application that runs the API.

    Args:
        app: The FastAPI application instance.
    """
    static_dir = Path(__file__).resolve().parent.parent / "ui" / "static"
    if static_dir.is_dir():
        app.mount("/ui", StaticFiles(directory=static_dir, html=True), name="ui")
