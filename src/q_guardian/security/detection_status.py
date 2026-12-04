"""Detection availability model and the degraded-detection policy.

A scan result must say whether the machine-learning layer actually ran. A risk
score of 0.0 is *not* evidence of availability: it is what a confident benign
prediction looks like, and also what a missing, corrupt or crashed model used to
look like. This module defines the explicit state that replaces that inference.

States (``MLStatus``)
---------------------
``available``       ML ran and every expected provider contributed.
``degraded``        ML ran but at least one expected provider did not contribute.
``unavailable``     ML was expected but produced no valid inference (model missing,
                    corrupt, detector crashed, or every provider failed).
``not_configured``  No ML detector is registered and none was declared as expected
                    (rule-only library use).
``disabled``        ML was turned off on purpose (``MLConfig.enabled`` is false).

Degraded-detection policy (``DegradedDetectionPolicy``)
-------------------------------------------------------
When ML is ``degraded`` or ``unavailable`` the decision is never a plain ALLOW.
The policy is a *floor*: it can raise a decision, never lower one.

* ``unavailable_action``: ``review`` (default), ``warn`` or ``reject``. ``reject``
  makes the API answer HTTP 503 (service unavailable) instead of returning a
  decision; library callers still receive a REVIEW decision, never ALLOW.
* ``partial_action``: ``warn`` (default) or ``review``.

There is deliberately no option that lets a degraded scan return a plain ALLOW.
Operators who run without ML on purpose set ``MLConfig.enabled = False``, which
is reported as ``disabled`` and is not degraded.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MLStatus(StrEnum):
    """Availability of the ML inference layer for one scan."""

    AVAILABLE = "available"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    NOT_CONFIGURED = "not_configured"
    DISABLED = "disabled"


# Stable, machine-readable reason codes. They never carry paths, exception text or secrets.
ML_MODEL_NOT_FOUND = "ml_model_not_found"
ML_MODEL_INTEGRITY_FAILED = "ml_model_integrity_failed"
ML_MODEL_LOAD_FAILED = "ml_model_load_failed"
ML_NOT_REGISTERED = "ml_detector_not_registered"
ML_DETECTOR_ERROR = "ml_detector_error"
ML_CLASSIFIER_ERROR = "ml_classifier_error"
ML_ALL_PROVIDERS_FAILED = "ml_all_providers_failed"
ML_PROVIDER_FAILED = "ml_provider_failed"
ML_OPTIONAL_PROVIDER_FAILED = "ml_optional_provider_failed"
ML_INFERENCE_ERROR = "ml_inference_error"
# Mode-specific: the requested inference mode needs a quantum provider the loaded model lacks.
# In ``hyd`` mode this is an optional-provider gap (classical still runs, status degraded); in
# ``qml`` mode there is nothing else to run, so the scan is unavailable.
ML_QUANTUM_NOT_AVAILABLE = "ml_quantum_not_available"
QML_NOT_AVAILABLE = "qml_not_available"

# Providers that extend the classical ensemble rather than being part of its required core. Their
# failure is reported (``degraded``) but does not by itself trigger the degraded-decision floor,
# because the classical providers still cover the prompt.
OPTIONAL_PROVIDER_IDS: frozenset[str] = frozenset({"qsvm"})

_MODE_BY_STATUS: dict[MLStatus, str] = {
    MLStatus.AVAILABLE: "rules_and_ml",
    MLStatus.DEGRADED: "rules_and_ml_degraded",
    MLStatus.UNAVAILABLE: "rules_only_degraded",
    MLStatus.NOT_CONFIGURED: "rules_only",
    MLStatus.DISABLED: "rules_only",
}

_WIN_PATH = re.compile(r"[A-Za-z]:[\\/][^\s'\"<>|]*")
_POSIX_PATH = re.compile(r"(?<![\w.:])/(?:[\w.\-~]+/)+[\w.\-~]*")


def redact_paths(text: str) -> str:
    """Replace filesystem paths in ``text`` so internal layout is never exposed."""
    return _POSIX_PATH.sub("<path>", _WIN_PATH.sub("<path>", text))


def classify_load_error(exc: BaseException | None) -> str:
    """Map a model-load failure to a stable reason code (never the raw message)."""
    if exc is None:
        return ML_MODEL_LOAD_FAILED
    if isinstance(exc, FileNotFoundError):
        return ML_MODEL_NOT_FOUND
    text = str(exc).lower()
    if "integrity" in text or "sha256" in text or "checksum" in text:
        return ML_MODEL_INTEGRITY_FAILED
    return ML_MODEL_LOAD_FAILED


class DegradedDetectionPolicy(BaseModel):
    """What the decision engine does when detection coverage is reduced."""

    model_config = ConfigDict(frozen=True)

    unavailable_action: Literal["review", "warn", "reject"] = Field(
        default="review",
        description="Floor when ML was expected but produced no valid inference.",
    )
    partial_action: Literal["warn", "review"] = Field(
        default="warn",
        description="Floor when ML ran but one or more expected providers did not contribute.",
    )


class ProviderStatus(BaseModel):
    """Public status of one inference provider (no error text, no paths)."""

    provider_id: str
    status: Literal["ok", "failed"]
    reason_code: str = ""


class DetectionStatus(BaseModel):
    """Explicit availability of the detection layers for one scan."""

    ml_status: MLStatus = Field(
        default=MLStatus.NOT_CONFIGURED, description="Availability of ML inference"
    )
    degraded: bool = Field(
        default=False, description="True when ML was expected but did not fully contribute"
    )
    required_failed: bool = Field(
        default=False,
        description=(
            "True when a required (non-optional) ML component did not contribute; only then "
            "does the degraded policy raise the decision"
        ),
    )
    detection_mode: str = Field(
        default="rules_only", description="Which layers produced this result"
    )
    reason_codes: list[str] = Field(default_factory=list, description="Why detection is degraded")
    providers: list[ProviderStatus] = Field(
        default_factory=list, description="Per-provider status of the ML ensemble"
    )
    policy_applied: str = Field(
        default="", description="Degraded policy action applied to the decision, if any"
    )
    decision_floor: str = Field(
        default="", description="Minimum decision enforced by the degraded policy, if any"
    )
    response_mode: Literal["decision", "service_unavailable"] = Field(
        default="decision",
        description="'service_unavailable' when the policy rejects the scan with HTTP 503",
    )

    @classmethod
    def build(
        cls,
        ml_status: MLStatus,
        reason_codes: list[str] | None = None,
        providers: list[ProviderStatus] | None = None,
        *,
        required_failed: bool | None = None,
    ) -> DetectionStatus:
        """Create a status with ``degraded`` and ``detection_mode`` derived from the state.

        ``required_failed`` defaults to True for UNAVAILABLE and False otherwise; pass it
        explicitly for DEGRADED when a required (non-optional) component is the one that failed.
        """
        if required_failed is None:
            required_failed = ml_status == MLStatus.UNAVAILABLE
        return cls(
            ml_status=ml_status,
            degraded=ml_status in (MLStatus.DEGRADED, MLStatus.UNAVAILABLE),
            required_failed=required_failed,
            detection_mode=_MODE_BY_STATUS[ml_status],
            reason_codes=list(dict.fromkeys(reason_codes or [])),
            providers=list(providers or []),
        )
