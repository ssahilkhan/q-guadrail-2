"""Canonical inference-result contract shared by ML, QML and HYD scans.

One scan produces one :class:`InferenceReport`, whatever mode ran. It is built only from what
actually happened (the detector's per-provider report and the detection status), never from a
score, so the API, the stored history record and the dashboard all describe the same facts.

Modes
-----
``ml``   classical ensemble only: rule engine, isolation forest, random forest, XGBoost.
``qml``  quantum provider only (QSVM).
``hyd``  classical ensemble and quantum provider fused together.
``auto`` (request only) run every provider the loaded model has; the *executed* mode says which
         of the three that turned out to be.

The *requested* mode is what the caller asked for. The *executed* mode is derived from which
providers returned a valid result that entered fusion, so a ``hyd`` request that only the
classical providers could serve reports ``executed = "ml"`` and ``fulfilled = False``.

Score semantics (kept deliberately separate)
--------------------------------------------
``risk.score``        The decision risk: derived from the findings by the decision engine
                      (severity weight x confidence). This is the pre-existing ``risk_score``.
``risk.model_score``  The fused model score in [0, 1]: the weighted soft-vote threat probability
                      over the contributing providers. ``None`` when no provider contributed:
                      an unavailable inference never has a score, benign or otherwise.
``confidence``        Weighted share of contributing providers whose own verdict (score >=
                      threshold) agrees with the fused verdict. It is an agreement measure, not
                      a calibrated probability, and is labelled as such.
"""

from __future__ import annotations

import contextvars
import math
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from q_guardian.security.detection_status import (
    ML_OPTIONAL_PROVIDER_FAILED,
    ML_PROVIDER_FAILED,
    OPTIONAL_PROVIDER_IDS,
    DetectionStatus,
    MLStatus,
)
from q_guardian.security.enums import classify_risk_tier

CONTRACT_VERSION = "1.0"

# Documented tolerance for recomputing the fused score from the provider scores. Provider scores
# are rounded to 4 decimals in the report, so the recomputation can differ by a few 1e-5.
FUSION_TOLERANCE = 1e-3


class InferenceMode(StrEnum):
    """Inference mode a caller can request."""

    AUTO = "auto"
    ML = "ml"
    QML = "qml"
    HYD = "hyd"


# Provider ids as registered on the HybridEvaluator fusion engine.
RULE_ENGINE = "rule-engine"
ISOLATION_FOREST = "isolation-forest"
RANDOM_FOREST = "random-forest"
XGBOOST = "xgboost"
QSVM = "qsvm"

PROVIDER_TYPES: dict[str, str] = {
    RULE_ENGINE: "rule",
    ISOLATION_FOREST: "classical_anomaly",
    RANDOM_FOREST: "classical_ml",
    XGBOOST: "classical_ml",
    QSVM: "quantum",
}
CLASSICAL_PROVIDER_IDS: frozenset[str] = frozenset(
    {RULE_ENGINE, ISOLATION_FOREST, RANDOM_FOREST, XGBOOST}
)
QUANTUM_PROVIDER_IDS: frozenset[str] = frozenset({QSVM})

# Mode requested by the current scan. Set by the API service around ``scan_prompt``; read by the
# detector, which is deliberately not given an extra parameter so third-party detectors keep
# working unchanged.
requested_inference_mode: contextvars.ContextVar[InferenceMode | None] = contextvars.ContextVar(
    "requested_inference_mode", default=None
)

# Quantum backend the caller asked the QSVM to run on. ``auto`` (or unset) means the backend the
# model was built with; any other value is an explicit request that is honoured or reported as
# unavailable, never replaced by a different backend.
QUANTUM_BACKEND_AUTO = "auto"
QUANTUM_BACKEND_IDS: tuple[str, ...] = ("local-simulator", "qiskit-aer", "pennylane")
# Backend type ids reported by the backends themselves -> the id a scan selects them by.
QUANTUM_BACKEND_BY_TYPE: dict[str, str] = {
    "local": "local-simulator",
    "qiskit_aer": "qiskit-aer",
    "pennylane": "pennylane",
}
requested_quantum_backend: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "requested_quantum_backend", default=None
)


def provider_type(provider_id: str) -> str:
    """Return the provider's type; unknown ids are reported as ``other``, never guessed."""
    return PROVIDER_TYPES.get(provider_id, "other")


def providers_for_mode(mode: InferenceMode | None, registered: list[str]) -> list[str]:
    """Return the registered providers a mode runs (order preserved)."""
    if mode in (None, InferenceMode.AUTO, InferenceMode.HYD):
        return list(registered)
    if mode == InferenceMode.ML:
        return [pid for pid in registered if pid not in QUANTUM_PROVIDER_IDS]
    return [pid for pid in registered if pid in QUANTUM_PROVIDER_IDS]


def derive_executed_mode(contributing: list[str]) -> InferenceMode | None:
    """Which mode actually ran, from the providers whose result entered fusion."""
    has_quantum = any(pid in QUANTUM_PROVIDER_IDS for pid in contributing)
    has_classical = any(pid not in QUANTUM_PROVIDER_IDS for pid in contributing)
    if has_quantum and has_classical:
        return InferenceMode.HYD
    if has_quantum:
        return InferenceMode.QML
    if has_classical:
        return InferenceMode.ML
    return None


class ProviderResult(BaseModel):
    """What one provider did in this scan."""

    provider_id: str
    provider_type: str = Field(description="rule, classical_anomaly, classical_ml, quantum, other")
    state: Literal["contributed", "failed", "not_requested", "not_available"] = Field(
        description=(
            "contributed: valid result entered fusion; failed: attempted, no valid result; "
            "not_requested: registered but outside the requested mode; "
            "not_available: needed by the requested mode but absent from the loaded model"
        )
    )
    attempted: bool = Field(description="Fusion invoked this provider")
    executed: bool = Field(
        description="The provider's own backend ran (False for a crash, timeout or busy queue)"
    )
    succeeded: bool = Field(description="Returned a valid prediction")
    score: float | None = Field(default=None, description="Risk score; only when succeeded")
    contributed: bool = Field(description="Entered the fused score and so the decision input")
    weight: float | None = Field(default=None, description="Configured fusion weight")
    effective_weight: float | None = Field(
        default=None, description="Weight after renormalizing over contributors; sums to 1"
    )
    execution_kind: str = ""
    backend: str = Field(default="", description="Backend type as the backend reported it")
    backend_id: str = Field(
        default="",
        description="The selectable id of the backend that ran (empty if none ran or unknown)",
    )
    is_hardware: bool = False
    reason_code: str = ""
    reason: str = Field(default="", description="Bounded, path-free explanation")


class ModeReport(BaseModel):
    """Requested versus executed mode."""

    requested: InferenceMode
    executed: InferenceMode | None = None
    fulfilled: bool = Field(description="The executed mode is what was requested")
    reason_codes: list[str] = Field(default_factory=list)
    requested_backend: str = Field(
        default=QUANTUM_BACKEND_AUTO,
        description="Quantum backend asked for; 'auto' is the backend the model was built with",
    )


class RiskReport(BaseModel):
    """Risk, in its two distinct meanings."""

    score: float = Field(ge=0.0, le=1.0, description="Decision risk derived from findings")
    tier: str = Field(
        default="benign",
        description="Graded risk band (benign/low/moderate/high/critical) for the decision",
    )
    model_score: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Fused model score; None if no valid inference"
    )
    model_score_meaning: str = "weighted soft-vote threat probability over contributing providers"
    decision_score_meaning: str = (
        "severity-weighted finding confidence, computed by the decision engine"
    )


class ConfidenceReport(BaseModel):
    """Confidence, labelled for what it is."""

    value: float | None = Field(default=None, ge=0.0, le=1.0)
    kind: str = "ensemble_agreement_uncalibrated"
    basis: list[str] = Field(default_factory=list, description="Providers that were compared")


class FusionReport(BaseModel):
    """How the fused model score was formed, with an independent recomputation."""

    strategy: str = "weighted_voting"
    fused_score: float | None = None
    recomputed_score: float | None = Field(
        default=None, description="sum(effective_weight x provider score), computed independently"
    )
    max_abs_difference: float | None = None
    reproducible: bool | None = Field(
        default=None, description="recomputed matches fused within the documented tolerance"
    )
    tolerance: float = FUSION_TOLERANCE
    threshold: float | None = None
    weights: dict[str, float] = Field(default_factory=dict, description="Configured, contributors")
    effective_weights: dict[str, float] = Field(default_factory=dict)
    excluded: list[str] = Field(default_factory=list)


class ModelReport(BaseModel):
    """The model the detector ran (runtime facts, not an artifact listing)."""

    detector: str = ""
    artifact: str = ""
    runtime_state: str = Field(default="unknown", description="loaded, not_loaded or unavailable")
    registered_providers: list[str] = Field(default_factory=list)
    quantum_state: str = Field(
        default="unknown", description="active, absent, incompatible or unknown"
    )


class PolicyReport(BaseModel):
    """Policy applied to this scan; filled in by the layers that apply it."""

    degraded_policy_applied: str = ""
    decision_floor: str = ""
    policy_evaluation: dict[str, Any] | None = None
    policy_override: bool = False
    decision_before_policy: str | None = None


class InferenceReport(BaseModel):
    """Canonical result of one scan, identical in shape for ML, QML and HYD."""

    contract_version: str = CONTRACT_VERSION
    mode: ModeReport
    decision: str
    risk: RiskReport
    confidence: ConfidenceReport
    detection: dict[str, Any] = Field(description="Availability: ml_status, degraded, reasons")
    providers: list[ProviderResult] = Field(default_factory=list)
    fusion: FusionReport | None = None
    model: ModelReport = Field(default_factory=ModelReport)
    execution: dict[str, Any] = Field(default_factory=dict)
    policy: PolicyReport = Field(default_factory=PolicyReport)
    findings_count: int = 0


def _finite_unit(value: Any) -> float | None:
    """Return ``value`` as a float in [0, 1] or None when it is missing or not finite."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0.0 or number > 1.0:
        return None
    return number


def _provider_results(
    *,
    requested: InferenceMode,
    meta: dict[str, Any],
) -> list[ProviderResult]:
    """Per-provider results from the detector's provider report."""
    report = {str(e.get("provider_id")): e for e in meta.get("providers", []) or []}
    scores: dict[str, Any] = meta.get("per_provider_scores", {}) or {}
    configured: dict[str, Any] = meta.get("configured_weights", {}) or {}
    contributing = [
        pid
        for pid, e in report.items()
        if e.get("is_valid") and _finite_unit(scores.get(pid)) is not None
    ]
    weight_total = sum(float(configured.get(pid, 0.0)) for pid in contributing)
    registered: list[str] = list(meta.get("registered_providers", []) or [])
    # Registered order first (the model's own provider order), then anything only the report names.
    ordered = list(dict.fromkeys([*registered, *report.keys()]))

    results: list[ProviderResult] = []
    for pid in ordered:
        entry = report.get(pid)
        ptype = provider_type(pid)
        weight = float(configured[pid]) if pid in configured else None
        if entry is None:
            in_scope = pid in providers_for_mode(requested, registered)
            results.append(
                ProviderResult(
                    provider_id=pid,
                    provider_type=ptype,
                    state="not_requested" if not in_scope else "failed",
                    attempted=False,
                    executed=False,
                    succeeded=False,
                    contributed=False,
                    weight=weight,
                    reason_code="" if not in_scope else ML_PROVIDER_FAILED,
                    reason="outside the requested mode" if not in_scope else "no result reported",
                )
            )
            continue
        ok = pid in contributing
        kind = str(entry.get("execution_kind", "unknown"))
        not_in_model = bool(entry.get("not_in_model"))
        explicit = str(entry.get("reason_code", ""))
        failed_code = (
            ML_OPTIONAL_PROVIDER_FAILED if pid in OPTIONAL_PROVIDER_IDS else ML_PROVIDER_FAILED
        )
        results.append(
            ProviderResult(
                provider_id=pid,
                provider_type=ptype,
                state="contributed" if ok else ("not_available" if not_in_model else "failed"),
                attempted=not not_in_model,
                executed=ok or (kind not in ("", "unknown") and not not_in_model),
                succeeded=ok,
                score=round(float(scores[pid]), 4) if ok else None,
                contributed=ok,
                weight=weight,
                effective_weight=(
                    round(float(configured.get(pid, 0.0)) / weight_total, 6)
                    if ok and weight_total > 0
                    else None
                ),
                # Classical providers do not report an execution kind; say what they are rather
                # than leaving a blank that reads as "unknown".
                execution_kind=(
                    "classical" if ok and kind in ("", "unknown") and ptype != "quantum" else kind
                ),
                backend=str(entry.get("backend", "")),
                backend_id=(
                    QUANTUM_BACKEND_BY_TYPE.get(str(entry.get("backend", "")), "")
                    if ok and ptype == "quantum"
                    else ""
                ),
                is_hardware=bool(entry.get("is_hardware", False)),
                reason_code="" if ok else (explicit or failed_code),
                reason="" if ok else str(entry.get("error", "")),
            )
        )
    return results


def _fusion_report(meta: dict[str, Any], providers: list[ProviderResult]) -> FusionReport | None:
    """Fusion section, with the fused score recomputed from the provider scores."""
    contributors = [p for p in providers if p.contributed and p.score is not None]
    excluded = [p.provider_id for p in providers if p.state in ("failed", "not_available")]
    fused = _finite_unit(meta.get("fused_score"))
    if not contributors or fused is None:
        return FusionReport(excluded=excluded) if providers else None
    weight_total = sum(float(p.weight or 0.0) for p in contributors)
    if weight_total <= 0:
        return FusionReport(fused_score=fused, excluded=excluded)
    recomputed = (
        sum(float(p.weight or 0.0) * float(p.score or 0.0) for p in contributors) / weight_total
    )
    diff = abs(recomputed - fused)
    return FusionReport(
        fused_score=fused,
        recomputed_score=round(recomputed, 6),
        max_abs_difference=round(diff, 6),
        reproducible=diff <= FUSION_TOLERANCE,
        threshold=_finite_unit(meta.get("threshold")),
        weights={p.provider_id: round(float(p.weight or 0.0), 6) for p in contributors},
        effective_weights={p.provider_id: float(p.effective_weight or 0.0) for p in contributors},
        excluded=excluded,
    )


def build_inference_report(
    *,
    requested: InferenceMode | None,
    detection: DetectionStatus,
    detectors_meta: dict[str, Any],
    decision: str,
    decision_risk: float,
    findings_count: int,
    processing_time_ms: float,
    ml_risk_reported: bool,
) -> InferenceReport:
    """Build the canonical report for one scan.

    Args:
        requested: Mode the caller asked for (None means ``auto``).
        detection: The availability state already computed for this scan.
        detectors_meta: ``InferenceResult.metadata["detectors"]`` (empty when ML did not run).
        decision: Final decision value from the decision engine.
        decision_risk: The decision engine's risk score.
        findings_count: Number of findings (rules and ML).
        processing_time_ms: Pipeline latency.
        ml_risk_reported: False when the model score must be withheld (unavailable inference).
    """
    mode_requested = requested or InferenceMode.AUTO
    # Only detectors that expose provider-level reporting take part in the contract today.
    name, meta = next(
        (
            (n, m)
            for n, m in detectors_meta.items()
            if isinstance(m, dict) and ("providers" in m or "registered_providers" in m)
        ),
        ("", {}),
    )

    providers = _provider_results(requested=mode_requested, meta=meta) if meta else []
    contributing = [p.provider_id for p in providers if p.contributed]
    executed = derive_executed_mode(contributing)
    fused_valid = ml_risk_reported and executed is not None
    fusion = _fusion_report(meta, providers) if meta else None
    if fusion is not None and not fused_valid:
        fusion = FusionReport(excluded=fusion.excluded)

    wanted = {
        InferenceMode.AUTO: executed,
        InferenceMode.ML: InferenceMode.ML,
        InferenceMode.QML: InferenceMode.QML,
        InferenceMode.HYD: InferenceMode.HYD,
    }[mode_requested]
    fulfilled = executed is not None and executed == wanted
    mode_codes = [c for c in detection.reason_codes if c.startswith(("qml_", "ml_quantum"))]
    for provider in providers:
        if provider.reason_code.startswith("quantum_backend_") and not provider.contributed:
            mode_codes.append(provider.reason_code)

    confidence_value = _finite_unit(meta.get("confidence")) if fused_valid else None
    model_score = _finite_unit(meta.get("fused_score")) if fused_valid else None
    runtime_state = (
        "unavailable"
        if meta.get("status") == "unavailable"
        else ("loaded" if meta.get("status") == "loaded" else "unknown")
    )
    return InferenceReport(
        mode=ModeReport(
            requested=mode_requested,
            executed=executed,
            fulfilled=fulfilled,
            reason_codes=list(dict.fromkeys(mode_codes)),
            requested_backend=str(meta.get("requested_quantum_backend") or QUANTUM_BACKEND_AUTO),
        ),
        decision=decision,
        risk=RiskReport(
            score=round(max(0.0, min(1.0, decision_risk)), 4),
            tier=classify_risk_tier(decision, decision_risk).value,
            model_score=model_score,
        ),
        confidence=ConfidenceReport(
            value=round(confidence_value, 4) if confidence_value is not None else None,
            basis=contributing if confidence_value is not None else [],
        ),
        detection=detection.model_dump(mode="json"),
        providers=providers,
        fusion=fusion,
        model=ModelReport(
            detector=name,
            artifact=str(meta.get("model", "")),
            runtime_state=runtime_state if meta else "not_loaded",
            registered_providers=list(meta.get("registered_providers", []) or []),
            quantum_state=str(meta.get("quantum_state", "unknown")),
        ),
        execution={
            "processing_time_ms": processing_time_ms,
            "ml_executed": detection.ml_status in (MLStatus.AVAILABLE, MLStatus.DEGRADED),
        },
        policy=PolicyReport(
            degraded_policy_applied=detection.policy_applied,
            decision_floor=detection.decision_floor,
        ),
        findings_count=findings_count,
    )
