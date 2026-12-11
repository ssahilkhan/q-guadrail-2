"""Analysis endpoints for the Q-Guardian console.

Submit prompts through the existing detection pipeline and inspect
the bounded scan history. No detection logic is implemented here —
the pipeline lives in :class:`q_guardian.ml.plugin.ThreatAnalysisPlugin`.
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from q_guardian.api.metrics import record_scan_decision
from q_guardian.api.services.analysis import get_analysis_service
from q_guardian.audit import set_audit_actor
from q_guardian.schemas.base import PaginatedResponseSchema, ResponseSchema
from q_guardian.schemas.console import AnalysisItemSchema, ScanRequestSchema, ThreatDetailSchema, ThresholdInfoSchema
from q_guardian.security.http_auth import Principal, get_current_principal, require_permission

logger = structlog.get_logger("api.analysis")

router = APIRouter()

service = get_analysis_service()


def _to_item(payload: dict[str, Any]) -> AnalysisItemSchema:
    """Project a raw analysis payload into the console item schema."""
    findings = payload.get("findings") or []
    high_severity = sum(
        1
        for finding in findings
        if str(finding.get("severity", "")).lower() in {"high", "critical"}
    )
    detection = payload.get("detection") or {}
    threshold_info = payload.get("threshold_info") or {}
    classification_boundaries = threshold_info.get("classification_boundaries") or {}
    return AnalysisItemSchema(
        ml_status=str(detection.get("ml_status", "unknown")),
        detection_degraded=bool(detection.get("degraded", False)),
        detection=detection,
        inference=payload.get("inference"),
        analysis_id=str(payload.get("analysis_id", "")),
        decision=str(payload.get("decision", "UNKNOWN")),
        risk_score=float(payload.get("risk_score", 0.0)),
        risk_percentage=int(payload.get("risk_percentage", round(payload.get("risk_score", 0.0) * 100))),
        risk_classification=str(payload.get("risk_classification", "LOW")),
        threshold_info=ThresholdInfoSchema(
            risk_threshold=float(threshold_info.get("risk_threshold", 0.7)),
            threshold_percentage=int(threshold_info.get("threshold_percentage", 70)),
            classification_boundaries={
                "low_max_percentage": classification_boundaries.get("low_max_percentage", 24),
                "medium_max_percentage": classification_boundaries.get("medium_max_percentage", 49),
                "high_max_percentage": classification_boundaries.get("high_max_percentage", 74),
            },
        ),
        threshold_exceeded=bool(payload.get("threshold_exceeded", False)),
        is_valid=bool(payload.get("is_valid", False)),
        finding_count=len(findings),
        high_severity_count=high_severity,
        processing_time_ms=float(payload.get("processing_time_ms", 0.0)),
        timestamp=payload.get("timestamp"),
        detected_keywords=payload.get("detected_keywords", []),
        detected_threats=[
            ThreatDetailSchema(
                rule_id=t.get("rule_id", ""),
                rule_name=t.get("rule_name", ""),
                category=t.get("category", ""),
                severity=t.get("severity", ""),
                matched_text=t.get("matched_text", ""),
                confidence=float(t.get("confidence", 0.0)),
            )
            for t in payload.get("detected_threats", [])
        ],
        policy_decision=str(payload.get("policy_decision", "ALLOW")),
        policy_reason=str(payload.get("policy_reason", "")),
        allowed=bool(payload.get("allowed", True)),
        response_action=payload.get("response_action"),
        response_status=payload.get("response_status"),
        response_reasoning=payload.get("response_reasoning"),
        payload=payload,
    )


@router.post(
    "/scan",
    response_model=ResponseSchema[AnalysisItemSchema],
    dependencies=[Depends(require_permission("scan:create"))],
)
async def scan_prompt(
    request: Request,
    body: ScanRequestSchema,
    principal: Principal = Depends(get_current_principal),  # noqa: B008
) -> ResponseSchema[AnalysisItemSchema]:
    """Run the detection pipeline on a prompt.

    Args:
        request: Incoming request (correlation ID hook).
        body: The prompt to analyze.

    Returns:
        The full analysis result wrapped in the standard envelope.
    """
    set_audit_actor(
        {
            "type": principal.auth_type,
            "subject": principal.subject,
            "roles": principal.roles,
            "scopes": principal.scopes,
            "jti": principal.jti,
        }
    )
    # ``mode`` is only passed when the caller chose one, so a service without mode support (or a
    # test double with the old signature) keeps working for ordinary requests.
    options: dict[str, str] = {}
    if body.mode:
        options["mode"] = body.mode
    if body.quantum_backend and body.quantum_backend != "auto":
        options["quantum_backend"] = body.quantum_backend
    result = await service.scan(body.prompt, principal=principal, **options)
    item = _to_item(result)
    record_scan_decision(item.decision)
    return ResponseSchema(
        success=True,
        message=f"Analysis completed with decision {item.decision}",
        data=item,
    )


@router.get(
    "/{analysis_id}",
    response_model=ResponseSchema[AnalysisItemSchema],
    dependencies=[Depends(require_permission("analysis:read"))],
)
async def get_analysis(
    request: Request,
    analysis_id: str,
    principal: Principal = Depends(get_current_principal),  # noqa: B008
) -> ResponseSchema[AnalysisItemSchema]:
    """Return a single analysis result by ID.

    Args:
        request: Incoming request.
        analysis_id: Analysis ID to retrieve.

    Returns:
        The stored analysis result.
    """
    is_admin = "admin" in principal.roles
    result = await service.get(analysis_id, user_id=principal.subject, is_admin=is_admin)
    if result is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return ResponseSchema(
        success=True,
        message="Analysis retrieved successfully",
        data=_to_item(result),
    )


@router.get(
    "",
    response_model=PaginatedResponseSchema[AnalysisItemSchema],
    dependencies=[Depends(require_permission("analysis:read"))],
)
async def list_analysis(
    request: Request,
    limit: int = Query(default=20, ge=1, le=200, description="Max items to return"),
    principal: Principal = Depends(get_current_principal),  # noqa: B008
) -> PaginatedResponseSchema[AnalysisItemSchema]:
    """List recent analyses, most recent first.

    Args:
        request: Incoming request.
        limit: Maximum number of items to return.

    Returns:
        A paginated list of analysis summaries.
    """
    is_admin = "admin" in principal.roles
    history = await service.history(user_id=principal.subject, is_admin=is_admin)
    items = [_to_item(payload) for payload in history[:limit]]
    return PaginatedResponseSchema(
        success=True,
        message="History retrieved successfully",
        data=items,
        total=len(items),
        page=1,
        page_size=limit,
        total_pages=1,
    )
