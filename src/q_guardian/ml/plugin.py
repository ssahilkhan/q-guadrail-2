"""ThreatAnalysisPlugin — generic orchestrator for rule-based, ML, and future quantum analysis."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.ml.config import MLConfig
from q_guardian.ml.inference.engine import InferenceEngine
from q_guardian.ml.models.model_manager import ModelManager
from q_guardian.plugins.base import Plugin
from q_guardian.response.engine.response_engine import ResponseEngine
from q_guardian.response.data import ResponseRequest, PolicyDecision, RiskAssessment
from q_guardian.response.enums import ResponseAction
from q_guardian.security.decision import SecurityDecisionEngine
from q_guardian.security.detection_status import (
    ML_ALL_PROVIDERS_FAILED,
    ML_CLASSIFIER_ERROR,
    ML_DETECTOR_ERROR,
    ML_INFERENCE_ERROR,
    ML_OPTIONAL_PROVIDER_FAILED,
    ML_PROVIDER_FAILED,
    OPTIONAL_PROVIDER_IDS,
    DetectionStatus,
    MLStatus,
    ProviderStatus,
)
from q_guardian.security.enums import PromptDecision
from q_guardian.security.inference_contract import build_inference_report, requested_inference_mode
from q_guardian.security.models import PromptAnalysis
from q_guardian.security.pipeline import (
    PromptFeatureExtractor,
    PromptNormalizer,
    PromptValidator,
    RuleEngine,
)

if TYPE_CHECKING:
    from q_guardian.framework.context import FrameworkContext
    from q_guardian.security.extensibility import PromptClassifier, PromptDetector

logger = structlog.get_logger("ml.threat_analysis")


def _detector_failed(meta: Any) -> bool:
    """True when a detector's metadata says it did not produce a valid inference.

    Detectors that report nothing (no ``status`` and no ``inference_valid``) are assumed to have
    run: the contract predates availability reporting and an empty dict is not a failure signal.
    """
    if not isinstance(meta, dict):
        return False
    if meta.get("inference_valid") is False:
        return True
    return str(meta.get("status", "")).lower() in {"unavailable", "error"}


def assess_detection(
    *,
    ml_enabled: bool,
    registered: int,
    declared_unavailable: str | None,
    ml_result: Any = None,
    inference_failed: bool = False,
) -> DetectionStatus:
    """Decide the explicit ML availability state for one scan.

    The state comes only from what ran and what failed, never from a risk score: a 0.0 score is
    what a benign prediction and a dead model both used to look like.

    Args:
        ml_enabled: ``MLConfig.enabled``.
        registered: Detectors plus classifiers registered on the inference engine.
        declared_unavailable: Reason code when ML was expected at startup but could not be
            registered (for example a missing model bundle); None when nothing was expected.
        ml_result: The engine's ``InferenceResult`` for this scan, if inference ran.
        inference_failed: True when the engine itself raised.
    """
    if not ml_enabled:
        return DetectionStatus.build(MLStatus.DISABLED)
    if registered == 0:
        if declared_unavailable:
            return DetectionStatus.build(MLStatus.UNAVAILABLE, [declared_unavailable])
        return DetectionStatus.build(MLStatus.NOT_CONFIGURED)
    if inference_failed or ml_result is None:
        return DetectionStatus.build(MLStatus.UNAVAILABLE, [ML_INFERENCE_ERROR])

    metadata = ml_result.metadata or {}
    detectors: dict[str, Any] = metadata.get("detectors", {}) or {}
    classifier_failures: list[str] = list(metadata.get("classifier_failures", []) or [])

    reasons: list[str] = []
    providers: list[ProviderStatus] = []
    failed_units = 0
    required_provider_failed = False
    optional_provider_failed = False
    for meta in detectors.values():
        detector_failed = _detector_failed(meta)
        if detector_failed:
            failed_units += 1
            reasons.append(str(meta.get("reason_code") or ML_DETECTOR_ERROR))
        if not isinstance(meta, dict):
            continue
        for entry in meta.get("providers", []) or []:
            provider_id = str(entry.get("provider_id", ""))
            ok = bool(entry.get("is_valid"))
            optional = provider_id in OPTIONAL_PROVIDER_IDS
            # A provider may name its own stable reason (e.g. the model has no quantum provider).
            default_code = ML_OPTIONAL_PROVIDER_FAILED if optional else ML_PROVIDER_FAILED
            code = "" if ok else str(entry.get("reason_code") or default_code)
            providers.append(
                ProviderStatus(
                    provider_id=provider_id, status="ok" if ok else "failed", reason_code=code
                )
            )
            if not ok and not detector_failed:
                reasons.append(code)
                if optional:
                    optional_provider_failed = True
                else:
                    required_provider_failed = True
    if classifier_failures:
        failed_units += len(classifier_failures)
        reasons.append(ML_CLASSIFIER_ERROR)

    if failed_units >= registered:
        return DetectionStatus.build(
            MLStatus.UNAVAILABLE, reasons or [ML_ALL_PROVIDERS_FAILED], providers
        )
    if failed_units > 0 or required_provider_failed or optional_provider_failed:
        # A failed detector or classifier, or a failed required provider, is a coverage gap the
        # degraded policy acts on. A failed optional provider (quantum) is reported but the
        # classical ensemble still covers the prompt, so it does not raise the decision.
        return DetectionStatus.build(
            MLStatus.DEGRADED,
            reasons,
            providers,
            required_failed=failed_units > 0 or required_provider_failed,
        )
    return DetectionStatus.build(MLStatus.AVAILABLE, [], providers)


def _quantum_summary(detectors_meta: dict[str, Any]) -> dict[str, Any] | None:
    """What the quantum provider did for this scan (None when no evaluator carries one).

    ``used`` is true only when it produced a valid prediction that entered fusion. A failed,
    timed-out or degenerate provider is reported with its reason, never as a score.
    """
    for meta in detectors_meta.values():
        for entry in meta.get("providers", []) if isinstance(meta, dict) else []:
            if entry.get("provider_id") == "qsvm":
                return {
                    "used": bool(entry.get("is_valid")),
                    "execution_kind": entry.get("execution_kind", "unknown"),
                    "backend": entry.get("backend", ""),
                    "is_hardware": bool(entry.get("is_hardware", False)),
                    "error": entry.get("error", ""),
                }
    return None


class ThreatAnalysisPlugin(Plugin):
    """Generic threat analysis plugin that orchestrates:
    1. Rule-based analysis (PromptSecurity pipeline)
    2. Classical ML detection (via registered PromptDetector/PromptClassifier)
    3. Future quantum analysis (via Module 6 ThreatClassifier)

    This plugin replaces PromptScannerPlugin for advanced use cases,
    combining all analysis layers into a single unified pipeline.

    Backward-compatible: if no ML models are registered, behaves
    identically to the rule-based PromptScannerPlugin.
    """

    def __init__(
        self,
        config: MLConfig | None = None,
        rule_config: Any | None = None,
    ) -> None:
        self._ml_config = config or MLConfig()

        # Rule-based pipeline (reused from security module)
        self._normalizer = PromptNormalizer()
        self._validator = PromptValidator()
        self._feature_extractor = PromptFeatureExtractor()
        self._rule_engine = RuleEngine()
        self._decision_engine = SecurityDecisionEngine(
            degraded_policy=self._ml_config.degraded_policy
        )
        # Set when ML is expected (enabled) but could not be registered, e.g. a missing model
        # bundle. Without it, "no detector" is indistinguishable from "rule-only by design".
        self._ml_declared_unavailable: str | None = None

        # ML components
        self._model_manager = ModelManager()
        self._inference_engine = InferenceEngine(
            registry=self._model_manager.registry,
            config=self._ml_config,
        )

        # Response Engine for security actions
        self._response_engine = ResponseEngine()

        self._context: FrameworkContext | None = None
        self._scan_count: int = 0
        self._block_count: int = 0
        self._ml_findings_count: int = 0

    @property
    def name(self) -> str:
        return "threat-analysis"

    @property
    def version(self) -> str:
        return "1.0.0"

    @property
    def author(self) -> str:
        return "Q-Guardian"

    @property
    def description(self) -> str:
        return "Unified threat analysis: rules + classical ML + quantum (future)"

    @property
    def interfaces(self) -> list[str]:
        return ["prompt_scanner"]

    @property
    def model_manager(self) -> ModelManager:
        return self._model_manager

    @property
    def inference_engine(self) -> InferenceEngine:
        return self._inference_engine

    @property
    def rule_engine(self) -> RuleEngine:
        return self._rule_engine

    @property
    def ml_config(self) -> MLConfig:
        """The ML configuration (including the degraded-detection policy)."""
        return self._ml_config

    @property
    def ml_declared_unavailable(self) -> str | None:
        """Reason code when ML was expected but could not be registered, else None."""
        return self._ml_declared_unavailable

    def declare_ml_unavailable(self, reason_code: str) -> None:
        """Record that ML is expected but could not be registered.

        From then on, scans report ``ml_status: unavailable`` (and the degraded policy applies)
        instead of looking like a deliberate rule-only deployment.

        Args:
            reason_code: A stable code from :mod:`q_guardian.security.detection_status`.
        """
        self._ml_declared_unavailable = reason_code
        logger.error("ml_declared_unavailable", reason_code=reason_code)

    def register_ml_detector(self, detector: PromptDetector) -> None:
        """Register an ML detector for enhanced analysis.

        Args:
            detector: The detector to register.
        """
        self._inference_engine.register_detector(detector)
        self._model_manager.register_model(detector)  # type: ignore[arg-type]
        logger.info("ml_detector_registered", detector=detector.name)

    def register_ml_classifier(self, classifier: PromptClassifier) -> None:
        """Register an ML classifier for enhanced analysis.

        Args:
            classifier: The classifier to register.
        """
        self._inference_engine.register_classifier(classifier)
        self._model_manager.register_model(classifier)  # type: ignore[arg-type]
        logger.info("ml_classifier_registered", classifier=classifier.name)

    async def initialize(self, context: FrameworkContext) -> None:
        """Initialize the plugin with framework context."""
        self._context = context
        logger.info("threat_analysis_initialized")

    async def start(self) -> None:
        """Start the plugin."""
        detector_count = self._inference_engine.detector_count
        classifier_count = self._inference_engine.classifier_count
        logger.info(
            "threat_analysis_started",
            rules=len(self._rule_engine.list_rules()),
            ml_detectors=detector_count,
            ml_classifiers=classifier_count,
            ml_enabled=self._ml_config.enabled,
        )

    async def stop(self) -> None:
        """Stop the plugin."""
        logger.info(
            "threat_analysis_stopped",
            scans=self._scan_count,
            blocks=self._block_count,
            ml_findings=self._ml_findings_count,
        )

    async def scan_prompt(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """Scan a prompt through the full unified pipeline.

        Pipeline:
        1. Normalize → Validate → Extract features (rule-based)
        2. Rule analysis
        3. ML inference (if enabled and detectors registered)
        4. Merge findings
        5. Decision
        """
        start = time.monotonic()
        self._scan_count += 1

        # Step 1: Normalize & Validate
        normalized = self._normalizer.normalize(prompt)
        validation_status, validation_errors = self._validator.validate(normalized)

        # Step 2: Extract features
        features = self._feature_extractor.extract(normalized)

        # Step 3: Rule analysis
        rule_findings = self._rule_engine.analyze(normalized, features)

        # Step 4: Build initial analysis
        analysis = PromptAnalysis(
            original_prompt=prompt,
            normalized_prompt=normalized,
            is_valid=(validation_status.value == "valid"),
            validation_status=validation_status,
            validation_errors=validation_errors,
            features=features,
            findings=rule_findings,
        )

        # Step 5: ML inference (if enabled)
        ml_result = None
        ml_findings_count = 0
        inference_failed = False
        detectors_meta: dict[str, Any] = {}
        registered = self._inference_engine.detector_count + self._inference_engine.classifier_count
        if self._ml_config.enabled and registered > 0:
            try:
                ml_result = await self._inference_engine.run(normalized, features)
                analysis.findings.extend(ml_result.findings)
                ml_findings_count = len(ml_result.findings)
                self._ml_findings_count += ml_findings_count
                detectors_meta = (ml_result.metadata or {}).get("detectors", {})
                analysis.metadata["ml_detectors"] = detectors_meta
                quantum = _quantum_summary(detectors_meta)
                if quantum is not None:
                    analysis.metadata["quantum"] = quantum
            except Exception:
                inference_failed = True
                ml_result = None
                logger.error("ml_inference_error", exc_info=True)

        # Availability is decided from what ran, never from a score.
        analysis.detection = assess_detection(
            ml_enabled=self._ml_config.enabled,
            registered=registered,
            declared_unavailable=self._ml_declared_unavailable,
            ml_result=ml_result,
            inference_failed=inference_failed,
        )
        if ml_result is not None and analysis.detection.ml_status != MLStatus.UNAVAILABLE:
            # A score is only reported when an inference actually produced one. When ML is
            # unavailable the engine's 0.0 is a placeholder, not a benign prediction.
            analysis.metadata["ml_risk_score"] = ml_result.risk_score
            analysis.metadata["ml_predictions"] = ml_result.predictions
            analysis.metadata["ml_anomaly_score"] = ml_result.anomaly_score

        # Step 6: Decision
        self._decision_engine.decide(analysis)

        # Step 7: Response Engine - execute security actions based on decision
        response_result = await self._execute_response(analysis)

        # Record timing
        elapsed_ms = (time.monotonic() - start) * 1000
        analysis.processing_time_ms = round(elapsed_ms, 2)
        analysis.metadata["ml_findings_count"] = ml_findings_count
        analysis.metadata["rule_findings_count"] = len(rule_findings)
        analysis.metadata["response_action"] = response_result.action.value
        analysis.metadata["response_status"] = response_result.status.value
        analysis.metadata["response_reasoning"] = response_result.reasoning

        # Canonical ML/QML/HYD result: built from what ran, identical in shape for every mode.
        analysis.inference = build_inference_report(
            requested=requested_inference_mode.get(),
            detection=analysis.detection,
            detectors_meta=detectors_meta,
            decision=analysis.decision.value,
            decision_risk=analysis.risk_score,
            findings_count=len(analysis.findings),
            processing_time_ms=analysis.processing_time_ms,
            ml_risk_reported=(
                ml_result is not None and analysis.detection.ml_status != MLStatus.UNAVAILABLE
            ),
        ).model_dump(mode="json")

        if analysis.decision == PromptDecision.BLOCK:
            self._block_count += 1

        # Publish events. No ML inference events when ML produced no valid inference: a
        # zero-risk InferenceCompleted would read as a benign prediction.
        event_ml_result = (
            None if analysis.detection.ml_status == MLStatus.UNAVAILABLE else ml_result
        )
        await self._publish_events(analysis, event_ml_result, features, normalized)

        return analysis.model_dump()

    async def _publish_events(
        self,
        analysis: PromptAnalysis,
        ml_result: Any = None,
        features: Any = None,
        normalized: str = "",
    ) -> None:
        """Publish analysis events including ML events."""
        if self._context is None or not hasattr(self._context, "event_bus"):
            return

        bus = self._context.event_bus
        source = f"plugin:{self.name}"

        from q_guardian.ml.events import (
            AnomalyDetected,
            EnsemblePrediction,
            FeatureExtracted,
            InferenceCompleted,
            ThreatClassified,
        )
        from q_guardian.security.events import (
            PromptAllowed,
            PromptAnalysisCompleted,
            PromptBlocked,
        )

        await bus.publish(
            PromptAnalysisCompleted(
                source=source,
                data=analysis.to_security_dict(),
            )
        )

        if analysis.decision == PromptDecision.BLOCK:
            await bus.publish(
                PromptBlocked(
                    source=source,
                    data=analysis.to_security_dict(),
                )
            )
        elif analysis.is_valid:
            await bus.publish(
                PromptAllowed(
                    source=source,
                    data=analysis.to_security_dict(),
                )
            )

        # Publish ML events if ML inference ran
        if ml_result is not None:
            await bus.publish(
                InferenceCompleted(
                    source=source,
                    data={
                        "analysis_id": analysis.analysis_id,
                        "is_anomaly": ml_result.is_anomaly,
                        "anomaly_score": ml_result.anomaly_score,
                        "risk_score": ml_result.risk_score,
                        "predicted_class": ml_result.predicted_class,
                        "confidence": ml_result.confidence,
                        "predictions": ml_result.predictions,
                        "findings_count": len(ml_result.findings),
                        "processing_time_ms": ml_result.processing_time_ms,
                    },
                )
            )

            if ml_result.is_anomaly:
                await bus.publish(
                    AnomalyDetected(
                        source=source,
                        data={
                            "analysis_id": analysis.analysis_id,
                            "anomaly_score": ml_result.anomaly_score,
                            "threshold": self._ml_config.anomaly_threshold,
                        },
                    )
                )

            if ml_result.predicted_class and ml_result.predicted_class != "benign":
                await bus.publish(
                    ThreatClassified(
                        source=source,
                        data={
                            "analysis_id": analysis.analysis_id,
                            "predicted_class": ml_result.predicted_class,
                            "confidence": ml_result.confidence,
                            "all_predictions": ml_result.predictions,
                        },
                    )
                )

            if ml_result.predictions:
                await bus.publish(
                    EnsemblePrediction(
                        source=source,
                        data={
                            "analysis_id": analysis.analysis_id,
                            "predictions": ml_result.predictions,
                            "predicted_class": ml_result.predicted_class,
                            "confidence": ml_result.confidence,
                        },
                    )
                )

        if features is not None:
            feature_count = len(features.__dict__) if hasattr(features, "__dict__") else 0
            await bus.publish(
                FeatureExtracted(
                    source=source,
                    data={
                        "analysis_id": analysis.analysis_id,
                        "prompt_length": len(normalized) if normalized else 0,
                        "feature_count": feature_count,
                    },
            )
        )

    async def _execute_response(self, analysis: PromptAnalysis) -> Any:
        """Execute the response engine based on the analysis decision."""
        from q_guardian.response.data import ResponseRequest, PolicyDecision, RiskAssessment
        from q_guardian.response.enums import ResponseAction
        from q_guardian.security.enums import PromptDecision

        # Map PromptDecision to policy action
        decision_action_map = {
            PromptDecision.ALLOW: "allow",
            PromptDecision.WARN: "warn",
            PromptDecision.REVIEW: "review",
            PromptDecision.BLOCK: "block",
        }

        policy_action = decision_action_map.get(analysis.decision, "allow")

        # Create policy decision object
        policy_decision = PolicyDecision(
            action=policy_action,
            outcome=analysis.decision.value,
            risk_score=analysis.risk_score,
            reason=analysis.recommendation,
        )

        # Create risk assessment
        risk_assessment = RiskAssessment(
            risk_level=analysis.risk_tier.value if hasattr(analysis.risk_tier, 'value') else str(analysis.risk_tier),
            threat_level=analysis.risk_tier.value if hasattr(analysis.risk_tier, 'value') else str(analysis.risk_tier),
            risk_score=analysis.risk_score,
        )

        # Create response request
        response_request = ResponseRequest(
            correlation_id=analysis.analysis_id,
            policy_decision=policy_decision,
            risk_assessment=risk_assessment,
        )

        # Execute response
        return self._response_engine.process(response_request)

    def health(self) -> dict[str, Any]:
        """Return plugin health status.

        ``degraded`` when ML is enabled and expected but could not be registered, so a missing
        model is no longer reported as plain "healthy".
        """
        ml_missing = (
            self._ml_config.enabled
            and self._inference_engine.detector_count + self._inference_engine.classifier_count == 0
            and self._ml_declared_unavailable is not None
        )
        return {
            "status": "degraded" if ml_missing else "healthy",
            "ml_unavailable_reason": self._ml_declared_unavailable if ml_missing else None,
            "plugin": self.name,
            "scan_count": self._scan_count,
            "block_count": self._block_count,
            "ml_findings_count": self._ml_findings_count,
            "rule_count": len(self._rule_engine.list_rules()),
            "ml_detectors": self._inference_engine.detector_count,
            "ml_classifiers": self._inference_engine.classifier_count,
            "ml_enabled": self._ml_config.enabled,
        }

    def configuration(self) -> dict[str, Any]:
        """Return plugin configuration."""
        return self._ml_config.model_dump()
