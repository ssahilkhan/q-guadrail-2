"""Security dashboard and threat inventory endpoints.

Exposes the security dashboard snapshot and the centralized threat detection
vocabulary inventory from real backend sources.

Read-only surface: it never mutates state and never fabricates numbers.
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Depends, Request

from q_guardian.api.services.analysis import get_analysis_service
from q_guardian.api.services.security_dashboard_service import (
    get_security_dashboard_service,
)
from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.http_auth import require_permission
from q_guardian.security.threat_inventory import (
    build_threat_inventory,
    get_category_summary,
    SAFE_ADMIN_INVENTORY,
    CATEGORY_DESCRIPTIONS,
)
from q_guardian.security.pipeline import RuleEngine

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


@router.get(
    "/threat-inventory",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("console:read"))],
)
async def threat_inventory(request: Request) -> ResponseSchema[dict[str, Any]]:
    """Return the centralized threat detection vocabulary inventory.

    Provides a complete, safe-for-admin display of all keywords, patterns,
    and detection rules actually supported by the Q-Guardian implementation.

    Args:
        request: Incoming request (correlation ID hook).

    Returns:
        Threat inventory organized by category with rule metadata.
    """
    service = get_analysis_service()
    rule_engine: RuleEngine = service.rule_engine
    rules = rule_engine.list_rules()

    inventory = build_threat_inventory(rules)
    summary = get_category_summary(rules)

    # Build detailed inventory for each category
    detailed = {}
    for category, cat_inv in inventory.items():
        detailed[category.value] = {
            "display_name": category.value.replace("_", " ").title(),
            "description": CATEGORY_DESCRIPTIONS.get(category, ""),
            "rule_ids": cat_inv.rule_ids,
            "keywords": cat_inv.keywords,
            "regex_patterns": cat_inv.regex_patterns[:20],  # Limit for display
            "pattern_count": cat_inv.count,
            "severities": list({p.severity.value for p in cat_inv.patterns}),
        }

    return ResponseSchema(
        success=True,
        message="Threat inventory retrieved",
        data={
            "summary": summary,
            "detailed": detailed,
            "total_patterns": sum(c["pattern_count"] for c in summary.values()),
            "total_rules": len(rules),
        },
    )
