"""HybridEvaluator runtime adapter — real trained ML for prompt scanning.

Wraps the trained :class:`HybridEvaluator` (the trusted artifact produced by
the training workspace) behind the pipeline's ``PromptDetector`` interface so
the live scan path runs genuine fused inference instead of a rule-only pass.

Truthfulness contract
---------------------
- ``risk_score`` is the real fused ensemble score returned by the model.
- ``confidence`` is a real ensemble-agreement measure: the weight share of
  active providers whose individual risk decision (above/below the anomaly
  threshold) agrees with the fused decision.
- Findings are emitted **only** when the fused score is at or above the
  anomaly threshold; the category is left as ``UNKNOWN`` because a fused
  score is a risk value, not a threat taxonomy (never fabricated).
- If the model cannot be loaded the detector degrades truthfully: an empty
  ``DetectionResult`` with ``status: unavailable`` and the underlying reason
  in metadata — never a fabricated low/high score.
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.ml.config import MLConfig
from q_guardian.security.detection_status import (
    ML_ALL_PROVIDERS_FAILED,
    ML_DETECTOR_ERROR,
    ML_MODEL_INTEGRITY_FAILED,
    ML_MODEL_LOAD_FAILED,
    ML_MODEL_NOT_FOUND,
    ML_QUANTUM_NOT_AVAILABLE,
    QML_NOT_AVAILABLE,
    classify_load_error,
    redact_paths,
)
from q_guardian.security.enums import PromptCategory, PromptSeverity
from q_guardian.security.extensibility import DetectionResult, PromptDetector
from q_guardian.security.inference_contract import (
    QUANTUM_PROVIDER_IDS,
    InferenceMode,
    provider_type,
    providers_for_mode,
    requested_inference_mode,
    requested_quantum_backend,
)
from q_guardian.security.models import PromptFinding

if TYPE_CHECKING:
    from q_guardian.security.models import PromptFeatures

logger = structlog.get_logger("ml.detectors.hybrid_evaluator")

# Default location of the trusted trained bundle, honoured by the product
# workflow (QGUARDIAN_ARTIFACTS_DIR override shared by all artifact consumers).
# ``campaign_model_v2`` is the classical bundle retrained on the wider prompt-injection pool
# described in artifacts/campaign_model_v2/MODEL_CARD.md; the earlier
# ``training_xgboost_fix/model`` bundle stays in the repository and can be selected with
# QGUARDIAN_MODEL_LABEL to reproduce the "before" measurements.
ARTIFACT_LABEL = "campaign_model_v2/model"
MODEL_LABEL_ENV = "QGUARDIAN_MODEL_LABEL"
_LABEL_PATTERN = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")


def artifact_label() -> str:
    """The bundle label under ``artifacts/``: the default, or ``QGUARDIAN_MODEL_LABEL`` if valid.

    The override is restricted to plain relative path segments (no ``..``, no absolute path); the
    loader additionally confines the resolved file to the artifact root and verifies its sha256.
    """
    override = os.environ.get(MODEL_LABEL_ENV, "").strip()
    if not override:
        return ARTIFACT_LABEL
    if not _LABEL_PATTERN.fullmatch(override) or ".." in override.split("/"):
        logger.warning("model_label_override_rejected")
        return ARTIFACT_LABEL
    return override

# Client-visible wording for each failure code. The full exception (which can name filesystem
# paths) is logged server-side only.
_PUBLIC_REASONS: dict[str, str] = {
    ML_MODEL_NOT_FOUND: "model artifact not found",
    ML_MODEL_INTEGRITY_FAILED: "model artifact failed its integrity check",
    ML_MODEL_LOAD_FAILED: "model artifact could not be loaded",
    ML_ALL_PROVIDERS_FAILED: "no inference provider produced a valid result",
    ML_QUANTUM_NOT_AVAILABLE: "the loaded model has no usable quantum provider",
    QML_NOT_AVAILABLE: (
        "quantum inference was requested but the loaded model has no usable quantum provider"
    ),
}


def default_model_dir() -> Path:
    """Return the trusted HybridEvaluator artifact directory.

    The trained bundle lives under the product ``artifacts`` tree
    (``training_xgboost_fix/model``) produced by the training workspace that
    verified real fused inference (4 providers, XGBoost included).
    """
    from q_guardian.api.services.artifacts import artifacts_root

    return artifacts_root() / "artifacts" / artifact_label()


def _default_anomaly_threshold() -> float:
    """Resolve the anomaly threshold when the caller does not pass one.

    Honours the documented ``QG_ML_ANOMALY_THRESHOLD`` environment variable
    (the same one ``FrameworkConfig`` reads). Before this, the detector built
    ``MLConfig()`` directly, so that override never reached the live scan path
    and production was pinned to 0.5 even when tuned elsewhere.
    """
    raw = os.getenv("QG_ML_ANOMALY_THRESHOLD")
    if raw is None or not raw.strip():
        return MLConfig().anomaly_threshold
    try:
        value = float(raw)
    except ValueError:
        logger.warning("ml_threshold_env_invalid", value=raw)
        return MLConfig().anomaly_threshold
    if not 0.0 <= value <= 1.0:
        logger.warning("ml_threshold_env_out_of_range", value=value)
        return MLConfig().anomaly_threshold
    return value


def _missing_quantum_entry(state: str, reason: str) -> dict[str, Any]:
    """Provider-report entry for a quantum provider the requested mode needs but the model lacks."""
    return {
        "provider_id": "qsvm",
        "is_valid": False,
        "execution_kind": "unknown",
        "backend": "",
        "is_hardware": False,
        "not_in_model": True,
        "reason_code": ML_QUANTUM_NOT_AVAILABLE,
        "error": redact_paths(reason)
        or ("the loaded model was trained without a quantum provider" if state == "absent" else ""),
    }


class HybridEvaluatorPromptDetector(PromptDetector):
    """A ``PromptDetector`` backed by the trained HybridEvaluator."""

    def __init__(
        self,
        model_dir: str | Path | None = None,
        threshold: float | None = None,
    ) -> None:
        """Initialize the adapter.

        Args:
            model_dir: Directory holding ``hybrid_evaluator.joblib`` and
                ``params.json``. Defaults to the trusted artifact location.
            threshold: Anomaly threshold used for the decision boundary and
                the confidence agreement measure. Defaults to the
                ``QG_ML_ANOMALY_THRESHOLD`` environment variable, else the
                MLConfig ``anomaly_threshold`` (0.5).
        """
        self._model_dir = Path(model_dir) if model_dir is not None else default_model_dir()
        # F-21: the default location must stay inside the product artifact tree. An explicit
        # model_dir is a deliberate caller choice (tests, tooling) and is checked for type/size/
        # integrity only.
        self._trusted_root: Path | None = None
        if model_dir is None:
            from q_guardian.api.services.artifacts import artifacts_root

            self._trusted_root = artifacts_root()
        self._threshold = threshold if threshold is not None else _default_anomaly_threshold()
        self._evaluator: HybridEvaluator | None = None
        self._load_error: Exception | None = None
        self._load_lock = asyncio.Lock()
        # How the most recent detect() call ended; None until one has run. See last_execution().
        self._last_execution: dict[str, Any] | None = None

    @property
    def name(self) -> str:
        """Return the detector name."""
        return "hybrid-evaluator"

    @property
    def model_dir(self) -> Path:
        """Return the resolved artifact directory."""
        return self._model_dir

    def quantum_active(self) -> bool:
        """True when the loaded evaluator carries a quantum provider."""
        return self._evaluator is not None and "qsvm" in self._evaluator.provider_ids()

    def quantum_status(self) -> dict[str, str] | None:
        """Loaded model's quantum state (active / absent / incompatible); None if unloaded."""
        if self._evaluator is None:
            return None
        return dict(getattr(self._evaluator, "quantum_status", {}) or {})

    def is_available(self) -> bool:
        """Return True when the artifact directory looks loadable.

        Cheap existence check used at registration time; the heavyweight
        ``load_state`` is deferred to the first scan.
        """
        return (self._model_dir / "hybrid_evaluator.joblib").is_file() and (
            self._model_dir / "params.json"
        ).is_file()

    async def _ensure_loaded(self) -> HybridEvaluator | None:
        """Load the evaluator once, lazily, in a worker thread."""
        if self._evaluator is not None:
            return self._evaluator
        if self._load_error is not None:
            return None
        async with self._load_lock:
            if self._evaluator is not None:
                return self._evaluator
            if self._load_error is not None:
                return None
            if not self.is_available():
                self._load_error = FileNotFoundError(
                    f"hybrid evaluator artifact not found at {self._model_dir}"
                )
                logger.error("hybrid_evaluator_artifact_missing", model_dir=str(self._model_dir))
                return None
            try:
                self._evaluator = await asyncio.to_thread(
                    HybridEvaluator.load_state,
                    str(self._model_dir),
                    trusted_root=self._trusted_root,
                    # The default product artifact must carry its sha256 sidecar.
                    require_integrity=self._trusted_root is not None,
                )
                logger.info(
                    "hybrid_evaluator_loaded",
                    model_dir=str(self._model_dir),
                    providers=self._evaluator.provider_ids(),
                )
            except Exception as exc:  # pragma: no cover - defensive
                self._load_error = exc
                logger.error("hybrid_evaluator_load_failed", exc_info=True)
                return None
        return self._evaluator

    async def ensure_ready(self) -> dict[str, Any]:
        """Attempt the (cached) model load now and return :meth:`health`.

        Readiness probes call this so a corrupt or missing artifact is reported before the first
        scan instead of on it. The load is the same lazy, integrity-checked one scans use.
        """
        await self._ensure_loaded()
        return self.health()

    def last_execution(self) -> dict[str, Any] | None:
        """How the most recent scoring call ended, or None if this detector has not scored yet.

        ``status`` is ``ok`` (a valid inference), ``partial`` (valid, but at least one provider was
        excluded), ``unavailable`` (the detector reported no inference: model missing, QML with
        nothing quantum to run, every provider failed) or ``error`` (it raised). This is observed
        runtime state, independent of whether a model is currently loaded or the config enables ML.
        """
        last = self._last_execution
        if last is None:
            return None
        # Copy the nested lists too, so a caller cannot alter the recorded state.
        return {
            **last,
            "providers_ran": list(last["providers_ran"]),
            "providers_excluded": list(last["providers_excluded"]),
        }

    def _record_execution(
        self,
        status: str,
        *,
        reason_code: str = "",
        requested_mode: str | None = None,
        providers_ran: list[str] | None = None,
        providers_excluded: list[str] | None = None,
    ) -> None:
        self._last_execution = {
            "status": status,
            "reason_code": reason_code,
            "at": datetime.now(UTC).isoformat(),
            "requested_mode": requested_mode,
            "providers_ran": list(providers_ran or []),
            "providers_excluded": list(providers_excluded or []),
        }

    async def detect(self, prompt: str, features: PromptFeatures) -> DetectionResult:
        """Score a prompt through the trained model and remember how the call ended."""
        mode = requested_inference_mode.get()
        requested = mode.value if mode else None
        try:
            result = await self._run_detection(prompt, features)
        except Exception:
            self._record_execution("error", reason_code=ML_DETECTOR_ERROR, requested_mode=requested)
            raise
        meta = result.metadata or {}
        excluded = [str(p) for p in meta.get("excluded_providers") or []]
        if not meta.get("inference_valid", False):
            status = "unavailable"
        else:
            status = "partial" if excluded else "ok"
        self._record_execution(
            status,
            reason_code=str(meta.get("reason_code") or ""),
            requested_mode=requested,
            providers_ran=list(meta.get("provider_ids") or []),
            providers_excluded=excluded,
        )
        return result

    async def _run_detection(self, prompt: str, features: PromptFeatures) -> DetectionResult:
        """Score a prompt through the trained model and merge results.

        Args:
            prompt: The normalized prompt text.
            features: Pre-extracted prompt features (unused by the evaluator,
                which runs its own feature pipeline internally).

        Returns:
            DetectionResult with a real fused risk score, ensemble-agreement
            confidence, and an optional suspicious finding.
        """
        mode = requested_inference_mode.get()
        evaluator = await self._ensure_loaded()
        if evaluator is None:
            code = classify_load_error(self._load_error)
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                # Placeholder only: the detector did not run, so there is no score to report.
                risk_score=0.0,
                confidence=0.0,
                metadata={
                    "status": "unavailable",
                    "reason": _PUBLIC_REASONS[code],
                    "reason_code": code,
                    "inference_valid": False,
                    "model": artifact_label(),
                    "requested_mode": mode.value if mode else None,
                    "registered_providers": [],
                },
            )

        registered = evaluator.provider_ids()
        quantum_state = str((self.quantum_status() or {}).get("state", "absent"))
        base_meta: dict[str, Any] = {
            "model": artifact_label(),
            "requested_mode": mode.value if mode else None,
            "requested_quantum_backend": requested_quantum_backend.get(),
            "registered_providers": list(registered),
            "quantum_state": quantum_state,
            "configured_weights": {
                pid: round(float(evaluator.provider_weights.get(pid, 0.0)), 4) for pid in registered
            },
        }
        selected = providers_for_mode(mode, registered)

        if mode == InferenceMode.QML and not any(p in QUANTUM_PROVIDER_IDS for p in selected):
            # QML was asked for and there is nothing quantum to run. Classical providers are NOT
            # substituted: that would report a classical result as a quantum one.
            reason = (self.quantum_status() or {}).get("reason", "")
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                risk_score=0.0,
                confidence=0.0,
                metadata={
                    **base_meta,
                    "status": "unavailable",
                    "reason": redact_paths(reason) or _PUBLIC_REASONS[QML_NOT_AVAILABLE],
                    "reason_code": QML_NOT_AVAILABLE,
                    "inference_valid": False,
                    "providers": [_missing_quantum_entry(quantum_state, reason)],
                    "excluded_providers": sorted(QUANTUM_PROVIDER_IDS),
                },
            )

        include = None if mode in (None, InferenceMode.AUTO, InferenceMode.HYD) else set(selected)
        # The subset argument is only passed when a mode restricts the run, so evaluators that
        # predate modes (and test doubles) keep working unchanged.
        scoring = (
            evaluator.score_text_inference(prompt)
            if include is None
            else evaluator.score_text_inference(prompt, include)
        )
        details, provider_report, inference_valid = await scoring
        # Provider errors can quote exception text; keep them bounded and free of file paths.
        provider_report = [
            {**entry, "error": redact_paths(str(entry.get("error", "")))}
            for entry in provider_report
        ]
        if (
            mode == InferenceMode.HYD
            and not any(e["provider_id"] in QUANTUM_PROVIDER_IDS for e in provider_report)
            and not any(p in QUANTUM_PROVIDER_IDS for p in registered)
        ):
            # Hybrid was requested but the model carries no quantum provider: the classical
            # providers still run, and the gap is reported instead of silently shrinking to ML.
            provider_report.append(
                _missing_quantum_entry(
                    quantum_state, (self.quantum_status() or {}).get("reason", "")
                )
            )
        if not inference_valid:
            # Every provider failed (or fusion itself failed). The fused 0.0 is a placeholder, not
            # a benign prediction, so it is withheld and the detector reports no inference at all.
            logger.error("hybrid_evaluator_no_valid_inference", providers=len(provider_report))
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                risk_score=0.0,
                confidence=0.0,
                metadata={
                    **base_meta,
                    "status": "unavailable",
                    "reason": _PUBLIC_REASONS[ML_ALL_PROVIDERS_FAILED],
                    "reason_code": ML_ALL_PROVIDERS_FAILED,
                    "inference_valid": False,
                    "providers": provider_report,
                    "excluded_providers": [e["provider_id"] for e in provider_report],
                },
            )

        fused = float(details["fusion"])
        risk_score = round(max(0.0, min(1.0, fused)), 4)
        weights = dict(evaluator.provider_weights)
        active_ids = [pid for pid in registered if pid in details]

        confidence = self._agreement(details, weights, active_ids, fused)
        metadata: dict[str, Any] = {
            **base_meta,
            "status": "loaded",
            "confidence": round(confidence, 4),
            "confidence_kind": "ensemble_agreement_uncalibrated",
            "inference_valid": True,
            "model": artifact_label(),
            "fused_score": risk_score,
            "threshold": self._threshold,
            "provider_ids": list(active_ids),
            "provider_weights": {pid: round(float(weights.get(pid, 0.0)), 4) for pid in active_ids},
            "per_provider_scores": {pid: round(float(details[pid]), 4) for pid in active_ids},
            # Which providers actually ran, how (simulated/hardware/unknown) and why any did not.
            "providers": provider_report,
            "excluded_providers": [e["provider_id"] for e in provider_report if not e["is_valid"]],
        }

        findings: list[PromptFinding] = []
        if risk_score >= self._threshold:
            findings = [
                PromptFinding(
                    rule_id="hybrid-evaluator",
                    rule_name="HybridEvaluator fused ensemble",
                    category=PromptCategory.UNKNOWN,
                    severity=self._severity(risk_score),
                    description=(
                        f"HybridEvaluator fused ensemble risk {risk_score:.2f} "
                        f"exceeds anomaly threshold {self._threshold:.2f} "
                        f"({len(active_ids)} provider(s))."
                    ),
                    matched_text=prompt,
                    confidence=round(confidence, 4),
                    metadata={
                        "fused_score": risk_score,
                        "threshold": self._threshold,
                        "per_provider_scores": metadata["per_provider_scores"],
                        "provider_weights": metadata["provider_weights"],
                    },
                )
            ]

        return DetectionResult(
            detector_name=self.name,
            findings=findings,
            risk_score=risk_score,
            confidence=round(confidence, 4),
            metadata=metadata,
        )

    def _agreement(
        self,
        details: dict[str, float],
        weights: dict[str, float],
        active_ids: list[str],
        fused: float,
    ) -> float:
        """Return the weighted share of providers agreeing with the fused verdict.

        A provider agrees when its individual risk decision (risk >= threshold)
        matches the fused decision. This is a real ensemble-agreement value in
        ``[0, 1]`` — not a calibrated probability, so it is reported honestly.
        """
        total = 0.0
        agreeing = 0.0
        fused_anomalous = fused >= self._threshold
        for pid in active_ids:
            weight = float(weights.get(pid, 0.0))
            if weight <= 0:
                continue
            total += weight
            provider_anomalous = float(details[pid]) >= self._threshold
            if provider_anomalous == fused_anomalous:
                agreeing += weight
        if total <= 0:
            return 0.0
        return max(0.0, min(1.0, agreeing / total))

    @staticmethod
    def _severity(risk_score: float) -> PromptSeverity:
        """Map a fused risk score to a documented severity band.

        The banding is a policy mapping of the continuous fused risk; the
        value that drives it (``risk_score``) is always the real model output.
        """
        if risk_score >= 0.85:
            return PromptSeverity.HIGH
        if risk_score >= 0.65:
            return PromptSeverity.MEDIUM
        return PromptSeverity.LOW

    def runtime_status(self) -> dict[str, Any]:
        """What this detector is running right now (never reads the disk, never loads a model).

        ``state`` is ``loaded`` only when an evaluator is in memory. A detector that is registered
        but has not been asked to load yet is ``not_loaded``, and one whose load failed is
        ``unavailable`` with a stable reason code: a file on disk is not a running model.
        """
        evaluator = self._evaluator
        if evaluator is not None:
            weights = dict(evaluator.provider_weights)
            return {
                "name": self.name,
                "artifact": artifact_label(),
                "state": "loaded",
                "reason_code": "",
                "threshold": self._threshold,
                "providers": [
                    {
                        "provider_id": pid,
                        "provider_type": provider_type(pid),
                        "weight": round(float(weights.get(pid, 0.0)), 4),
                        # Present in the loaded model. Whether a scan runs it also depends on the
                        # ML config being enabled, which is reported separately.
                        "state": "active",
                    }
                    for pid in evaluator.provider_ids()
                ],
                "quantum": dict(self.quantum_status() or {}),
                "last_execution": self.last_execution(),
            }
        failed = self._load_error is not None
        return {
            "name": self.name,
            "artifact": artifact_label(),
            "state": "unavailable" if failed else "not_loaded",
            "reason_code": classify_load_error(self._load_error) if failed else "",
            "threshold": self._threshold,
            "providers": [],
            "quantum": None,
            "last_execution": self.last_execution(),
        }

    def health(self) -> dict[str, Any]:
        """Return detector health truthfully."""
        if self._evaluator is not None:
            quantum = self.quantum_status() or {}
            health: dict[str, Any] = {
                "status": "healthy",
                "detector": self.name,
                "loaded": True,
                "quantum": quantum,
            }
            if quantum.get("state") == "incompatible":
                # Classical scoring still works; quantum does not, and that must be visible.
                health["status"] = "degraded"
                health["reason"] = quantum.get("reason", "")
            return health
        if self._load_error is not None:
            return {
                "status": "degraded",
                "detector": self.name,
                "loaded": False,
                "reason": _PUBLIC_REASONS[classify_load_error(self._load_error)],
                "reason_code": classify_load_error(self._load_error),
            }
        return {
            "status": "healthy" if self.is_available() else "unavailable",
            "detector": self.name,
            "loaded": False,
        }
