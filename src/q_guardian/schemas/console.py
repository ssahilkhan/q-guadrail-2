"""Request/response schemas for the console UI API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from q_guardian.schemas.base import BaseSchema
from q_guardian.utils.datetime_utils import get_utc_now

MAX_PROMPT_LENGTH = 100_000


class ScanRequestSchema(BaseSchema):
    """Request body for scanning a prompt through the detection pipeline."""

    prompt: str = Field(
        ...,
        min_length=1,
        max_length=MAX_PROMPT_LENGTH,
        description="Prompt text to analyze",
    )
    mode: Literal["auto", "ml", "qml", "hyd"] | None = Field(
        default=None,
        description=(
            "Inference mode: ml (classical providers), qml (quantum provider only), hyd "
            "(classical + quantum fused) or auto/omitted (every provider the loaded model has). "
            "The response reports the mode that actually executed."
        ),
    )
    quantum_backend: Literal["auto", "local-simulator", "qiskit-aer", "pennylane"] | None = Field(
        default=None,
        description=(
            "Quantum backend for the QSVM: auto/omitted uses the backend the model was built "
            "with. An explicit backend is used or reported unavailable; it is never replaced by "
            "another one. Only affects scans that run the quantum provider (qml, hyd, auto)."
        ),
    )


class ThreatDetailSchema(BaseSchema):
    """Detail of a detected threat/keyword."""

    rule_id: str = Field(description="Rule identifier")
    rule_name: str = Field(description="Human-readable rule name")
    category: str = Field(description="Threat category")
    severity: str = Field(description="Finding severity")
    matched_text: str = Field(description="Text that triggered the match")
    confidence: float = Field(ge=0.0, le=1.0, description="Detection confidence")


class ThresholdInfoSchema(BaseSchema):
    """Threshold and classification boundary information."""

    risk_threshold: float = Field(ge=0.0, le=1.0, description="Risk threshold (0-1)")
    threshold_percentage: int = Field(ge=0, le=100, description="Risk threshold as percentage")
    classification_boundaries: dict[str, int] = Field(
        description="Classification boundaries as percentages"
    )


class AnalysisItemSchema(BaseSchema):
    """Summary of a single analysis result."""

    analysis_id: str = Field(description="Unique analysis ID")
    decision: str = Field(description="ALLOW / WARN / REVIEW / BLOCK decision")
    risk_score: float = Field(ge=0.0, le=1.0, description="Derived risk score")
    risk_percentage: int = Field(ge=0, le=100, description="Risk score as percentage")
    risk_classification: str = Field(description="Risk classification: LOW, MEDIUM, HIGH, CRITICAL")
    threshold_info: ThresholdInfoSchema = Field(description="Threshold and classification boundaries")
    threshold_exceeded: bool = Field(description="Whether risk score exceeded the threshold")
    is_valid: bool = Field(description="Whether the input passed validation")
    finding_count: int = Field(ge=0, description="Number of findings")
    high_severity_count: int = Field(ge=0, description="HIGH/CRITICAL finding count")
    processing_time_ms: float = Field(ge=0.0, description="Pipeline latency in ms")
    ml_status: str = Field(
        default="unknown",
        description=(
            "available / degraded / unavailable / not_configured / disabled. 'unknown' only for "
            "records stored before availability reporting existed; never inferred from a score."
        ),
    )
    detection_degraded: bool = Field(
        default=False, description="True when ML was expected but degraded or unavailable"
    )
    detection: dict[str, Any] = Field(
        default_factory=dict,
        description="Detection availability: mode, reason codes, providers, policy applied",
    )
    inference: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Canonical ML/QML/HYD inference report: requested vs executed mode, per-provider "
            "participation, fusion, risk/confidence semantics. None for records stored before "
            "the contract existed (never reconstructed)."
        ),
    )
    detected_keywords: list[str] = Field(default_factory=list, description="Detected malicious keywords/patterns")
    detected_threats: list[ThreatDetailSchema] = Field(default_factory=list, description="Detailed threat information")
    policy_decision: str = Field(default="ALLOW", description="Policy engine decision: ALLOW, BLOCK, REVIEW, WARN")
    policy_reason: str = Field(default="", description="Reason for the policy decision")
    allowed: bool = Field(default=True, description="Whether the prompt was allowed")
    response_action: str | None = Field(default=None, description="Response engine action: ALLOW, BLOCK, WARN, QUARANTINE, ESCALATE, etc.")
    response_status: str | None = Field(default=None, description="Response execution status: COMPLETED, FAILED, TIMED_OUT, etc.")
    response_reasoning: list[str] | None = Field(default=None, description="Response engine reasoning steps")
    timestamp: datetime = Field(default_factory=get_utc_now, description="When the analysis ran")
    payload: dict[str, Any] = Field(description="Full analysis payload")
