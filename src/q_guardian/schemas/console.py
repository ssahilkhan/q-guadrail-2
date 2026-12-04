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


class AnalysisItemSchema(BaseSchema):
    """Summary of a single analysis result."""

    analysis_id: str = Field(description="Unique analysis ID")
    decision: str = Field(description="ALLOW / WARN / REVIEW / BLOCK decision")
    risk_score: float = Field(ge=0.0, le=1.0, description="Derived risk score")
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
    timestamp: datetime = Field(default_factory=get_utc_now, description="When the analysis ran")
    payload: dict[str, Any] = Field(description="Full analysis payload")
