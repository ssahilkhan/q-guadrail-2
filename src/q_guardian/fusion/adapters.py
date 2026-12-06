"""Fusion adapters for Q-Guardian framework.

Provides conversion utilities between provider prediction formats
and the threat prediction models used by the fusion engine.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from q_guardian.security.detection_status import (
    MLStatus,
    ProviderStatus,
    DetectionStatus,
)
from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity
from q_guardian.security.models import PromptFinding
from q_guardian.security.inference_contract import (
    InferenceMode,
    provider_type,
    providers_for_mode,
    QUANTUM_PROVIDER_IDS,
    RULE_ENGINE,
    ISOLATION_FOREST,
    RANDOM_FOREST,
    XGBOOST,
    QSVM,
    CLASSICAL_PROVIDER_IDS,
)
from q_guardian.security.extensibility import DetectionResult, PromptFinding


def provider_result_from_meta(
    entry: Dict[str, Any],
    pid: str,
) -> Dict[str, Any]:
    """Convert a provider metadata entry to a result dict.

    Args:
        entry: Provider report entry from detector metadata.
        pid: Provider ID string.

    Returns:
        Dict with standardized provider result fields.
    """
    ok = bool(entry.get("is_valid", False))
    kind = str(entry.get("execution_kind", "unknown"))
    backend = str(entry.get("backend", ""))
    is_hardware = bool(entry.get("is_hardware", False))
    reason_code = str(entry.get("reason_code", "")) if not ok else ""
    reason = str(entry.get("error", "")) if not ok else ""

    ptype = provider_type(pid)

    effective_weight: Optional[float] = None
    if ok:
        weights = [float(e.get("configured_weight", 0.0)) for e in [] or []]
        if weights:
            effective_weight = round(
                float(entry.get("configured_weight", 0.0))
                / max(sum(weights), 1e-10),
                4,
            )

    return {
        "provider_id": pid,
        "provider_type": ptype,
        "state": "contributed" if ok else ("not_available" if entry.get("not_in_model") else "failed"),
        "attempted": not entry.get("not_in_model", False),
        "executed": ok or (kind not in ("", "unknown") and not entry.get("not_in_model", False)),
        "succeeded": ok,
        "score": round(float(entry.get("score", 0.0)), 4) if ok else None,
        "contributed": ok,
        "weight": float(entry.get("weight", 0.0)),
        "effective_weight": effective_weight,
        "execution_kind": (
            "classical" if ok and kind in ("", "unknown") and ptype != "quantum" else kind
        ),
        "backend": backend,
        "backend_id": (
            "local-simulator"
            if ok and ptype == "quantum" and backend == ""
            else ""
        ),
        "is_hardware": is_hardware,
        "reason_code": reason_code if not ok else "",
        "reason": reason if not ok else "",
    }


def detect_result_from_fusion(
    risk_score: float,
    confidence: float,
    findings: List[Dict[str, Any]],
    ml_status: str = "available",
    detection_mode: str = "rules_and_ml",
    metadata: Optional[Dict[str, Any]] = None,
) -> DetectionResult:
    """Build a ``DetectionResult`` from fusion output.

    Args:
        risk_score: Fused risk score in [0, 1].
        confidence: Ensemble agreement confidence in [0, 1].
        findings: List of finding dicts from individual providers.
        ml_status: ML availability status.
        detection_mode: Which layers produced this result.
        metadata: Additional metadata dict.

    Returns:
        DetectionResult with findings, risk score, confidence, and metadata.
    """
    prompt_findings: List[PromptFinding] = []

    for finding_data in findings:
        category = str(finding_data.get("category", "unknown")).lower()
        severity = str(finding_data.get("severity", "low")).lower()
        prompt_findings.append(
            PromptFinding(
                rule_id=finding_data.get("rule_id", "fusion"),
                rule_name=finding_data.get("name", "Fused Ensemble"),
                category=category,
                severity=severity,
                description=finding_data.get("description", ""),
                matched_text=finding_data.get("matched_text", ""),
                confidence=float(finding_data.get("confidence", confidence)),
                metadata=finding_data.get("metadata", {}),
            )
        )

    return DetectionResult(
        detector_name="hybrid-fusion",
        findings=prompt_findings,
        risk_score=risk_score,
        confidence=round(confidence, 4),
        metadata={
            "ml_status": ml_status,
            "detection_mode": detection_mode,
            **(metadata or {}),
        },
    )


def assessment_from_detection_status(
    ml_status: MLStatus,
    reason_codes: Optional[List[str]] = None,
    providers: Optional[List[ProviderStatus]] = None,
    required_failed: bool = False,
) -> DetectionStatus:
    """Build a ``DetectionStatus`` from an ``MLStatus`` value.

    This mirrors the logic in ``q_guardian.ml.plugin.assess_detection``
    but uses the framework's own ``MLStatus`` enum.

    Args:
        ml_status: The ML availability status.
        reason_codes: Why detection is degraded.
        providers: Per-provider status of the ML ensemble.
        required_failed: Whether a required (non-optional) component failed.

    Returns:
        DetectionStatus with ``ml_status``, ``degraded``, ``required_failed``,
        ``detection_mode``, ``reason_codes``, and ``providers`` set appropriately.
    """
    from q_guardian.security.detection_status import DegradedDetectionPolicy, _MODE_BY_STATUS

    policy = DegradedDetectionPolicy()
    required_failed_val = required_failed or ml_status == MLStatus.UNAVAILABLE

    return DetectionStatus.build(
        ml_status=ml_status,
        degraded=ml_status in (MLStatus.DEGRADED, MLStatus.UNAVAILABLE),
        required_failed=required_failed_val,
        detection_mode=_MODE_BY_STATUS[ml_status],
        reason_codes=list(reason_codes or []),
        providers=list(providers or []),
    )


def mode_from_requested(
    requested: Optional[str] = None,
    registered: Optional[List[str]] = None,
) -> str:
    """Derive the executed mode from requested mode and registered providers.

    Args:
        requested: Requested inference mode string ("ml", "qml", "hyd", "auto").
        registered: List of registered provider IDs.

    Returns:
        Executed mode string.
    """
    from q_guardian.security.inference_contract import InferenceMode, derive_executed_mode

    mode = InferenceMode(requested) if requested else InferenceMode.AUTO
    if registered:
        contributing = [
            pid
            for pid in registered
            if pid in (CLASSICAL_PROVIDER_IDS | QUANTUM_PROVIDER_IDS)
        ]
        executed = derive_executed_mode(contributing)
        return executed.value if executed else mode.value
    return mode.value


__all__ = [
    "provider_result_from_meta",
    "detect_result_from_fusion",
    "assessment_from_detection_status",
    "mode_from_requested",
]
