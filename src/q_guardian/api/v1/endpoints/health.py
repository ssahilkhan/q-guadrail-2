"""Health check endpoint for Q-Guardian.

Provides liveness and readiness probes for monitoring.
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Request, Response

from q_guardian.config.settings import get_settings
from q_guardian.database.health import check_database_health
from q_guardian.schemas.base import HealthResponseSchema, ReadyResponseSchema

logger = structlog.get_logger("api.health")

router = APIRouter()


@router.get("", response_model=HealthResponseSchema)
@router.get("/", response_model=HealthResponseSchema)
async def health_check(request: Request) -> HealthResponseSchema:
    """Perform a health check.

    Returns application status, version, environment, and database health.
    Used as a liveness probe for container orchestrators.

    Returns:
        HealthResponseSchema with comprehensive health information.
    """
    settings = get_settings()
    db_health = await check_database_health()

    overall_status = "healthy" if db_health["status"] == "healthy" else "degraded"

    return HealthResponseSchema(
        status=overall_status,
        application=settings.app.name,
        version=settings.app.version,
        environment=settings.app.environment.value,
        timestamp=datetime.now(UTC),
        database=db_health,
    )


@router.get("/ready", response_model=ReadyResponseSchema)
async def readiness_check(request: Request, response: Response) -> ReadyResponseSchema:
    """Perform a readiness check.

    Returns whether the application is ready to serve traffic.
    Checks database connectivity and critical service dependencies.
    Used as a readiness probe for container orchestrators.

    Returns:
        ReadyResponseSchema with readiness status and details.
    """
    settings = get_settings()
    db_health = await check_database_health()

    db_ready = db_health["status"] == "healthy"
    overall_ready = db_ready
    if not overall_ready:
        # Orchestrators key on the status code, not the body.
        response.status_code = 503

    return ReadyResponseSchema(
        ready=overall_ready,
        application=settings.app.name,
        version=settings.app.version,
        environment=settings.app.environment.value,
        timestamp=datetime.now(UTC),
        database=db_ready,
    )
