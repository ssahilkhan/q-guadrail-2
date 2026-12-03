"""Security dashboard endpoints (Phase 5).

Exposes the security dashboard snapshot aggregated by
:class:`~q_guardian.api.services.security_dashboard_service.SecurityDashboardService`
from real backend sources (configuration, component health, persisted analysis
history, persisted scan history, analytics summary).

Read-only surface: it never mutates state and never fabricates numbers. The
permission vocabulary in use (`console:read`) is the existing authenticated
console surface permission.
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Depends, Request

from q_guardian.api.services.security_dashboard_service import (
    get_security_dashboard_service,
)
from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.http_auth import require_permission

logger = structlog.get_logger("api.security")

router = APIRouter()


@router.get(
    "/dashboard",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("console:read"))],
)
async def security_dashboard(request: Request) -> ResponseSchema[dict[str, Any]]:
    """Return the security dashboard snapshot.

    Aggregates posture, threats, risk distribution, trends, system health,
    detection statistics and recent security events from real backend sources.

    Args:
        request: Incoming request (correlation ID hook).

    Returns:
        The security dashboard snapshot.
    """
    data = await get_security_dashboard_service().dashboard()
    return ResponseSchema(
        success=True,
        message="Security dashboard snapshot computed",
        data=data,
    )
