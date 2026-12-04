"""Health check endpoint for Q-Guardian.

Provides liveness and readiness probes for monitoring.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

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
    ml = await _ml_readiness()
    # Missing ML is "degraded" (scans still answer under the degraded policy), and only makes the
    # service not ready when that policy would reject scans with HTTP 503.
    overall_ready = db_ready and bool(ml.get("accepting_scans", True))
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
        degraded=bool(ml.get("degraded", False)),
        ml=ml,
    )


async def _ml_readiness() -> dict[str, Any]:
    """ML availability for the readiness probe; a probe failure is reported, never hidden."""
    try:
        from q_guardian.api.services.analysis import get_analysis_service

        return await get_analysis_service().ml_readiness()
    except Exception:
        logger.error("ml_readiness_unavailable", exc_info=True)
        return {
            "ml_status": "unknown",
            "degraded": True,
            "accepting_scans": True,
            "reason_codes": ["ml_readiness_probe_failed"],
            "detectors": [],
        }
