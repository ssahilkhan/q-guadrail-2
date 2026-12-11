"""AnalysisService — thin API facade over the existing detection pipeline.

Reuses :class:`ThreatAnalysisPlugin` (normalize -> validate -> features ->
rules -> optional ML/quantum -> policy -> decision) without duplicating any detection
logic, and persists a bounded scan history in MongoDB for the console UI.

The service is deliberately read-mostly: the only mutation it exposes is
submitting a prompt through the existing scan pipeline.
"""

from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.api.services.model_inventory import artifact_inventory, inference_summary
from q_guardian.api.services.research import research_snapshot
from q_guardian.audit import (
    EventType,
    Outcome,
    emit_audit_event,
    get_correlation_id,
    set_correlation_id,
)
from q_guardian.config.settings import SecuritySettings, get_settings
from q_guardian.database.repositories.analysis_history import (
    AnalysisHistoryRepository,
    build_default_history_repository,
)
from q_guardian.evaluation.pipeline import SCAN_FUSION_STRATEGY
from q_guardian.evaluation.scan_backends import capabilities as scan_backend_capabilities
from q_guardian.exceptions.base import DetectionUnavailableError
from q_guardian.ml.config import MLConfig
from q_guardian.ml.plugin import ThreatAnalysisPlugin
from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.exceptions import PolicyNotFoundError
from q_guardian.quantum.fusion.strategies import (
    IMPLEMENTED_STRATEGIES,
    INTERFACE_ONLY_STRATEGIES,
    describe_strategies,
)
from q_guardian.risk.enums import RiskClassification
from q_guardian.security.config import PromptSecurityConfig
from q_guardian.security.decision import SecurityDecisionEngine
from q_guardian.security.detection_status import (
    ML_DETECTOR_ERROR,
    ML_MODEL_LOAD_FAILED,
    ML_MODEL_NOT_FOUND,
    ML_PROVIDER_FAILED,
    MLStatus,
)
from q_guardian.security.enums import PromptDecision
from q_guardian.security.inference_contract import (
    InferenceMode,
    requested_inference_mode,
    requested_quantum_backend,
)
from q_guardian.security.models import PromptAnalysis

if TYPE_CHECKING:
    from q_guardian.security.pipeline import RuleEngine

logger = structlog.get_logger("api.analysis")

# Quantum backends shipped with the framework. Names match the `name`
# properties in q_guardian.quantum.backends. `requires` is the optional
# SDK whose presence determines runtime availability.
_QUANTUM_BACKENDS: tuple[dict[str, str], ...] = (
    {
        "name": "local-simulator",
        "requires": "",
        "description": "Pure-Python statevector simulator (no external SDK)",
    },
    {
        "name": "qiskit-aer",
        "requires": "qiskit_aer",
        "description": "Qiskit Aer statevector and qasm simulators",
    },
    {
        "name": "qiskit-runtime",
        "requires": "qiskit_ibm_runtime",
        "description": "Qiskit IBM Runtime remote backend",
    },
)

# Pipeline stage inventory for the console components view.
_COMPONENTS: tuple[dict[str, Any], ...] = (
    {
        "id": "normalize",
        "name": "Normalization",
        "status": "active",
        "detail": "Unicode NFKC, hidden-character stripping, whitespace collapsing",
    },
    {
        "id": "validate",
        "name": "Validation",
        "status": "active",
        "detail": "Length, line, encoding and structural input limits",
    },
    {
        "id": "features",
        "name": "Feature Extraction",
        "status": "active",
        "detail": "Statistical, keyword and structural prompt features",
    },
    {
        "id": "rules",
        "name": "Rule Engine",
        "status": "active",
        "detail": "Built-in and custom detection rules",
    },
    {
        "id": "ml",
        "name": "Classical ML",
        "status": "available",
        "detail": "Isolation Forest, Random Forest and XGBoost detectors",
    },
    {
        "id": "quantum",
        "name": "Quantum",
        "status": "available",
        "detail": "Local simulator plus optional Qiskit backends",
    },
    {
        "id": "policy",
        "name": "Policy Engine",
        "status": "active",
        "detail": "Advanced policy evaluation with default-deny",
    },
    {
        "id": "decision",
        "name": "Decision Engine",
        "status": "active",
        "detail": "ALLOW / WARN / REVIEW / BLOCK cascade",
    },
    {
        "id": "response",
        "name": "Response Orchestration",
        "status": "inactive",
        "detail": (
            "Library only: not connected to the scan path; no notification or SIEM transport"
        ),
    },
)

# Classical ML component, reported from live state (see AnalysisService._ml_state).
_ML_COMPONENT_BASE = "Isolation Forest, Random Forest and XGBoost detectors"
_ML_COMPONENT_STATUS: dict[str, str] = {
    "disabled": "inactive",
    "not_registered": "inactive",
    "registered": "available",
    "loaded": "active",
}
_ML_COMPONENT_NOTE: dict[str, str] = {
    "disabled": "disabled by configuration",
    "not_registered": "no models registered",
    "registered": "registered, not loaded yet",
    "loaded": "active",
}

# Keys never exposed by the configuration endpoint, regardless of source.
_REDACTED_KEYS = frozenset(
    {"secret_key", "api_key", "password", "token", "client_secret", "private_key"}
)


_DECISION_ORDER: dict[PromptDecision, int] = {
    PromptDecision.ALLOW: 0,
    PromptDecision.WARN: 1,
    PromptDecision.REVIEW: 2,
    PromptDecision.BLOCK: 3,
}
_POLICY_ACTION_DECISION: dict[str, PromptDecision] = {
    "deny": PromptDecision.BLOCK,
    "block": PromptDecision.BLOCK,
    "reject": PromptDecision.BLOCK,
    "review": PromptDecision.REVIEW,
    "warn": PromptDecision.WARN,
}


def _redact_url(url: str) -> str:
    """Return a URL with any embedded credentials redacted."""
    if not url:
        return ""
    if "://" not in url:
        return "<redacted>"
    scheme, rest = url.split("://", 1)
    if "@" in rest:
        _, host = rest.rsplit("@", 1)
        return f"{scheme}://***@{host}"
    return f"{scheme}://{rest}"


class AnalysisService:
    """Facade exposing the existing pipeline to the API layer."""

    def __init__(
        self,
        history_repository: AnalysisHistoryRepository | None = None,
        policy_engine: AdvancedPolicyEngine | None = None,
    ) -> None:
        """Initialize the service.

        Args:
            history_repository: Persistent scan-history store. Defaults
                to the MongoDB-backed repository; tests may inject an
                in-memory double.
            policy_engine: Advanced policy engine for policy evaluation.
                Defaults to a new engine with default config.
        """
        self._plugin = ThreatAnalysisPlugin()
        if MLConfig().enabled:
            self._register_hybrid_evaluator_detector()
        self._history: AnalysisHistoryRepository = (
            history_repository
            if history_repository is not None
            else build_default_history_repository()
        )
        self._policy_engine = policy_engine or AdvancedPolicyEngine(PolicyEngineConfig())

    def _register_hybrid_evaluator_detector(self) -> None:
        """Register the trained HybridEvaluator as the runtime ML detector.

        Runtime ML is on by default (``MLConfig.enabled``). The detector is
        only registered when the trusted artifact exists, and the heavy model
        load is deferred to the first scan (lazy, in a worker thread). If
        anything prevents registration the pipeline remains rule-only and
        truthful — never fabricated.
        """

        def _attempt_registration() -> None:
            from q_guardian.ml.detectors.hybrid_evaluator import (
                HybridEvaluatorPromptDetector,
            )

            detector = HybridEvaluatorPromptDetector()
            if detector.is_available():
                self._plugin.inference_engine.register_detector(detector)
            else:
                # ML is enabled, so a missing bundle is a degraded deployment, not a rule-only one.
                self._plugin.declare_ml_unavailable(ML_MODEL_NOT_FOUND)

        try:
            _attempt_registration()
        except Exception:
            logger.warning("ml_detector_registration_skipped", exc_info=True)
            self._plugin.declare_ml_unavailable(ML_MODEL_LOAD_FAILED)

    @property
    def plugin(self) -> ThreatAnalysisPlugin:
        """Return the underlying threat analysis plugin."""
        return self._plugin

    @property
    def rule_engine(self) -> RuleEngine:
        """Return the rule engine used by the pipeline."""
        return self._plugin.rule_engine

    @property
    def policy_engine(self) -> AdvancedPolicyEngine:
        """Return the advanced policy engine."""
        return self._policy_engine

    @property
    def history_repository(self) -> AnalysisHistoryRepository:
        """Return the persistent scan-history repository."""
        return self._history

    async def scan(
        self,
        prompt: str,
        correlation_id: str | None = None,
        mode: str | None = None,
        quantum_backend: str | None = None,
        principal: Principal | None = None,
    ) -> dict[str, Any]:
        """Run the existing scan pipeline on a prompt and persist the result.

        Pipeline:
        1. Normalize & Validate
        2. Extract features
        3. Rule analysis
        4. ML inference (if enabled)
        5. Policy evaluation (NEW - F-01)
        6. Decision
        """
        # Set correlation ID for audit trail (F-08)
        cid = correlation_id or get_correlation_id()
        if cid:
            set_correlation_id(cid)

        # Emit scan initiated audit event (F-08)
        # No explicit actor: build_event binds the authenticated principal set by the endpoint
        # (falling back to the system actor for internal callers), so audit names the caller.
        await emit_audit_event(
            source_module="api.services.analysis",
            event_type=EventType.SCAN_INITIATED,
            resource={"type": "scan", "identifier": "", "action": "scan"},
            decision={"outcome": Outcome.STARTED, "reason": "scan_initiated"},
            context={"request_id": cid} if cid else None,
        )

        try:
            # Run the existing threat analysis plugin scan
            token = requested_inference_mode.set(InferenceMode(mode) if mode else None)
            backend_token = requested_quantum_backend.set(quantum_backend)
            try:
                result = await self._plugin.scan_prompt(prompt)
            finally:
                requested_quantum_backend.reset(backend_token)
                requested_inference_mode.reset(token)

            # Degraded-detection policy "reject": answer 503 rather than return any verdict.
            # (The default policy returns a REVIEW/WARN decision instead.)
            detection = result.get("detection") or {}
            if detection.get("response_mode") == "service_unavailable":
                raise DetectionUnavailableError(
                    message=(
                        "Detection is unavailable and the configured policy does not return "
                        "a verdict in this state."
                    ),
                    details={
                        "ml_status": detection.get("ml_status"),
                        "detection_mode": detection.get("detection_mode"),
                        "reason_codes": detection.get("reason_codes", []),
                        "policy_applied": detection.get("policy_applied"),
                    },
                )

            # Extract context for policy evaluation
            policy_context = self._build_policy_context(result, prompt)

            # Evaluate policy engine (F-01). The policy layer only escalates the detection
            # decision, so "no active policy" leaves that decision standing (and says so);
            # any other policy error still propagates and fails the scan closed.
            try:
                policy_result = self._policy_engine.evaluate(policy_context)
            except PolicyNotFoundError:
                policy_result = None
                result["policy_evaluation"] = {"status": "no_active_policy", "action": None}
                logger.warning("policy_not_configured", detail="detection decision unchanged")

            if policy_result is not None:
                result["policy_evaluation"] = {
                    "policy_id": policy_result.policy_id,
                    "policy_name": policy_result.policy_name,
                    "action": policy_result.action,
                    "matched_rules": policy_result.matched_rules,
                    "severity": policy_result.severity,
                    "execution_time_ms": policy_result.execution_time_ms,
                }

                # The policy layer only escalates: a matched "warn" policy must never lower a
                # BLOCK or REVIEW the detection layer already reached.
                policy_action = str(policy_result.action).strip().lower()
                policy_decision = _POLICY_ACTION_DECISION.get(policy_action)
                if policy_decision is not None:
                    current = PromptDecision(str(result["decision"]).lower())
                    if _DECISION_ORDER[policy_decision] > _DECISION_ORDER[current]:
                        result["decision"] = policy_decision.value
                        result["policy_override"] = True

            self._finalize_inference(result)

            # Enhance result with unified risk classification and threat details
            enhanced_result = self._enhance_result(result)

            # Attach user_id for ownership scoping (G-04 cross-user data exposure fix)
            if principal is not None:
                enhanced_result["user_id"] = principal.subject

            # Persist result
            await self._history.add(enhanced_result)

            # Emit scan completed audit event (F-08)
            await emit_audit_event(
                source_module="api.services.analysis",
                event_type=EventType.SCAN_COMPLETED,
                resource={
                    "type": "scan",
                    "identifier": enhanced_result.get("analysis_id", ""),
                    "action": "scan",
                },
                decision={
                    "outcome": Outcome.ALLOWED
                    if enhanced_result.get("decision") == "allow"
                    else Outcome.DENIED,
                    "reason": "scan_completed",
                    "policy_id": policy_result.policy_id if policy_result else "",
                    "matched_rules": policy_result.matched_rules if policy_result else [],
                },
                context={"request_id": cid} if cid else None,
            )

            return enhanced_result

        except Exception as e:
            # Emit scan failed audit event (F-08)
            await emit_audit_event(
                source_module="api.services.analysis",
                event_type=EventType.SCAN_FAILED,
                resource={"type": "scan", "identifier": "", "action": "scan"},
                decision={"outcome": Outcome.ERROR, "reason": "scan_failed"},
                context={"request_id": cid} if cid else None,
                failure_details={
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "retryable": False,
                },
            )
            raise

    @staticmethod
    def _finalize_inference(result: dict[str, Any]) -> None:
        """Record the policy outcome and the final decision on the canonical inference report."""
        inference = result.get("inference")
        if not isinstance(inference, dict):
            return
        policy = inference.setdefault("policy", {})
        policy["decision_before_policy"] = inference.get("decision")
        policy["policy_evaluation"] = result.get("policy_evaluation")
        policy["policy_override"] = bool(result.get("policy_override", False))
        inference["decision"] = result.get("decision", inference.get("decision"))

    def _enhance_result(self, result: dict[str, Any]) -> dict[str, Any]:
        """Enhance the scan result with unified risk classification, threshold info, and threat details."""
        # Convert findings to PromptAnalysis for the decision engine
        findings_data = result.get("findings", [])
        findings = []
        for f in findings_data:
            from q_guardian.security.models import PromptFinding
            from q_guardian.security.enums import PromptCategory, PromptSeverity
            finding = PromptFinding(
                rule_id=f.get("rule_id", ""),
                rule_name=f.get("rule_name", ""),
                category=PromptCategory(f.get("category", "unknown")),
                severity=PromptSeverity(f.get("severity", "low")),
                description=f.get("description", ""),
                matched_text=f.get("matched_text", ""),
                confidence=f.get("confidence", 0.0),
                metadata=f.get("metadata", {}),
            )
            findings.append(finding)

        # Create a PromptAnalysis object for the decision engine
        analysis = PromptAnalysis(
            analysis_id=result.get("analysis_id", ""),
            original_prompt=result.get("original_prompt", ""),
            normalized_prompt=result.get("normalized_prompt", ""),
            is_valid=result.get("is_valid", True),
            validation_status=result.get("validation_status"),
            features=result.get("features"),
            findings=findings,
            decision=result.get("decision"),
            risk_score=result.get("risk_score", 0.0),
            risk_tier=result.get("risk_tier"),
            recommendation=result.get("recommendation", ""),
            processing_time_ms=result.get("processing_time_ms", 0.0),
            metadata=result.get("metadata", {}),
            detection=result.get("detection"),
            inference=result.get("inference"),
        )

        # Use the decision engine to get classification and enhanced info
        decision_result = self.plugin._decision_engine.decide_with_classification(analysis)

        # Update result with enhanced information
        result["risk_percentage"] = decision_result["risk_percentage"]
        result["risk_classification"] = decision_result["risk_classification"].value
        result["threshold_info"] = decision_result["threshold_info"]
        result["threshold_exceeded"] = decision_result["threshold_exceeded"]
        result["detected_keywords"] = decision_result["detected_keywords"]
        result["detected_threats"] = decision_result["detected_threats"]
        result["policy_decision"] = decision_result["policy_decision"]
        result["policy_reason"] = decision_result["policy_reason"]
        result["allowed"] = decision_result["allowed"]

        # Add response engine information
        result["response_action"] = result.get("metadata", {}).get("response_action")
        result["response_status"] = result.get("metadata", {}).get("response_status")
        result["response_reasoning"] = result.get("metadata", {}).get("response_reasoning")

        return result

    def _build_policy_context(self, analysis_result: dict[str, Any], prompt: str) -> dict[str, Any]:
        """Build context dictionary for policy evaluation from analysis result."""
        findings = analysis_result.get("findings", [])
        ml_risk_score = analysis_result.get("metadata", {}).get("ml_risk_score", 0.0)
        ml_anomaly_score = analysis_result.get("metadata", {}).get("ml_anomaly_score", 0.0)

        # Count findings by severity
        severity_counts: dict[str, int] = {}
        for f in findings:
            severity = f.get("severity", "low")
            severity_counts[severity] = severity_counts.get(severity, 0) + 1

        return {
            "prompt": prompt,
            "prompt_length": len(prompt),
            "findings_count": len(findings),
            "critical_findings": severity_counts.get("critical", 0),
            "high_findings": severity_counts.get("high", 0),
            "medium_findings": severity_counts.get("medium", 0),
            "low_findings": severity_counts.get("low", 0),
            # Numeric defaults keep comparator rules evaluable; they are NOT evidence of a benign
            # prediction. Rules that care must read ml_status / detection_degraded.
            "ml_risk_score": ml_risk_score,
            "ml_anomaly_score": ml_anomaly_score,
            "ml_status": (analysis_result.get("detection") or {}).get("ml_status", "unknown"),
            "detection_degraded": bool((analysis_result.get("detection") or {}).get("degraded")),
            "decision": analysis_result.get("decision", "allow"),
            "risk_score": analysis_result.get("risk_score", 0.0),
        }

    async def history(self, user_id: str | None = None, is_admin: bool = False) -> list[dict[str, Any]]:
        """Return the bounded scan history (most recent first).

        Args:
            user_id: If provided and not admin, only return records owned by this user.
            is_admin: If True, return all records regardless of ownership.
        """
        return await self._history.list_recent(user_id=user_id, is_admin=is_admin)

    async def get(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any] | None:
        """Return a single analysis result by ID, or None.

        Args:
            analysis_id: The analysis ID to retrieve.
            user_id: If provided and not admin, only return the record if owned by this user.
            is_admin: If True, return the record regardless of ownership.
        """
        return await self._history.get_by_id(analysis_id, user_id=user_id, is_admin=is_admin)

    def rules(self) -> list[dict[str, Any]]:
        """Return the enabled detection rules as JSON-safe dicts."""
        return [rule.model_dump() for rule in self.rule_engine.list_rules()]

    def components(self) -> list[dict[str, Any]]:
        """Return the pipeline stage inventory with live status."""
        rule_count = len(self.rule_engine.list_rules())
        ml_state = self._ml_state()
        components: list[dict[str, Any]] = []
        for component in _COMPONENTS:
            item = {**component, "detail": self._component_detail(component, rule_count, ml_state)}
            if component["id"] == "ml":
                item["status"] = _ML_COMPONENT_STATUS[ml_state]
            components.append(item)
        return components

    def models_status(self) -> dict[str, Any]:
        """Return ML model and quantum backend status."""
        manager = self._plugin.model_manager
        models = [
            {
                "name": meta.name,
                "model_type": meta.model_type.value,
                "backend": meta.backend.value,
                "version": meta.version,
                "status": meta.status.value,
                "description": meta.description,
            }
            for meta in manager.list_models()
        ]
        quantum = [
            {
                "name": backend["name"],
                "requires": backend["requires"],
                "description": backend["description"],
                "installed": self._sdk_installed(backend["requires"]),
            }
            for backend in _QUANTUM_BACKENDS
        ]
        detectors = list(self._plugin.inference_engine._detectors)
        runtime = [d.runtime_status() for d in detectors if hasattr(d, "runtime_status")]
        registered_dirs = {
            Path(model_dir).resolve()
            for d in detectors
            if (model_dir := getattr(d, "model_dir", None))
        }
        inventory = artifact_inventory(registered_dirs)
        active_providers = [
            p["provider_id"] for r in runtime if r["state"] == "loaded" for p in r["providers"]
        ]
        ml_enabled = bool(self._plugin.ml_config.enabled)
        return {
            "ml": {
                # The independent facts, each reported on its own and never inferred from another:
                #   config        ML enabled in configuration (says nothing about the rest)
                #   artifacts     a bundle exists on disk
                #   registered    a detector/classifier is registered on the inference engine
                #   runtime       a registered detector has really loaded a model (+ last execution)
                #   providers     the providers of a loaded model
                # ``active`` is the one derived flag: a scan runs ML right now, i.e. ML is enabled
                # AND a model is loaded. A registered-but-unloaded detector is not active.
                "config": {"enabled": ml_enabled},
                "registration_failure_reason": self._plugin.ml_declared_unavailable,
                "active": ml_enabled and bool(active_providers),
                "detector_count": self._plugin.inference_engine.detector_count,
                "classifier_count": self._plugin.inference_engine.classifier_count,
                "total_models": manager.health()["total_models"],
                "loaded_models": manager.health()["loaded_models"],
                "models": models,
                # Four distinct facts, never merged: on disk / registered / loaded / providers.
                "artifacts": inventory,
                "registered": [
                    {"name": str(getattr(d, "name", "unknown")), "kind": "detector"}
                    for d in detectors
                ]
                + [
                    {"name": str(getattr(c, "name", "unknown")), "kind": "classifier"}
                    for c in self._plugin.inference_engine._classifiers
                ],
                "runtime": runtime,
                "active_providers": active_providers,
            },
            "quantum": {
                # Active only when a loaded scan model actually carries a quantum provider.
                "active": any(
                    getattr(d, "quantum_active", lambda: False)()
                    for d in self._plugin.inference_engine._detectors
                ),
                # Per loaded scan model: active / absent / incompatible (with the reason).
                "model_status": [
                    status
                    for d in self._plugin.inference_engine._detectors
                    if (status := getattr(d, "quantum_status", lambda: None)()) is not None
                ],
                # Separate facts: capability is not participation. Participation in live scans
                # is reported per scan (``inference.providers``) and aggregated by /summary.
                "capability": {
                    "local_simulator": True,
                    "sdk_backends_installed": [b["name"] for b in quantum if b["installed"]],
                },
                # Backends a scan may select (request field ``quantum_backend``). "Available" here
                # means the SDK is importable; the backend that actually ran is on each scan.
                "scan_backends": scan_backend_capabilities(),
                "scan_backend_default": "auto (the backend the model was built with)",
                "scan_backend_model_built_with": "local-simulator",
                "artifact_trained_with_quantum": [
                    a["label"] for a in inventory if a["trained_with_quantum"]
                ],
                "provider_initialized": any(
                    (r.get("quantum") or {}).get("state") == "active" for r in runtime
                ),
                # Flat lists are kept for existing clients; ``fusion`` is the honest breakdown.
                "fusion_strategies": list(IMPLEMENTED_STRATEGIES),
                "fusion_interface_only": list(INTERFACE_ONLY_STRATEGIES),
                "fusion": {
                    "scan_strategy": SCAN_FUSION_STRATEGY,
                    "selectable_per_scan": False,
                    "strategies": describe_strategies(SCAN_FUSION_STRATEGY),
                    "note": (
                        f"Live scans always fuse with '{SCAN_FUSION_STRATEGY}'; there is no "
                        "per-scan or configured strategy selection. The other strategies are "
                        "implemented and tested through the fusion engine API only."
                    ),
                },
                "backends": quantum,
            },
        }

    def configuration(self) -> dict[str, Any]:
        """Return a sanitized view of application configuration.

        Never includes secrets (secret keys, tokens, passwords, raw URLs
        with credentials) or internal filesystem paths.
        """
        settings = get_settings()
        from q_guardian.security.pipeline import _DEFAULT_SUSPICIOUS_KEYWORDS

        prompt_config = PromptSecurityConfig()
        # The config scans actually obey (the plugin's), not a freshly built default.
        ml_config = self._plugin.ml_config
        prompt_dump = prompt_config.model_dump()
        # Resolve suspicious_keywords: show actual defaults if not overridden
        if prompt_dump.get("suspicious_keywords") is None:
            prompt_dump["suspicious_keywords"] = _DEFAULT_SUSPICIOUS_KEYWORDS
            prompt_dump["suspicious_keywords_note"] = "using built-in defaults"
        return {
            "application": {
                "name": settings.app.name,
                "version": settings.app.version,
                "environment": settings.app.environment.value,
                "debug": settings.app.debug,
                "host": settings.app.host,
                "port": settings.app.port,
            },
            "database": {
                "configured": bool(settings.database.url),
                "database": settings.database.database,
                "url_redacted": _redact_url(settings.database.url),
            },
            "security": {
                "jwt_algorithm": settings.security.jwt_algorithm,
                "jwt_expiration_minutes": settings.security.jwt_expiration_minutes,
                "secret_key_configured": _is_secret_key_configured(settings.security),
            },
            "prompt_security": _safe_dict(prompt_dump),
            "ml": {
                "enabled": ml_config.enabled,
                "auto_save": ml_config.auto_save,
                "anomaly_threshold": ml_config.anomaly_threshold,
                "classification_threshold": ml_config.classification_threshold,
                "max_features": ml_config.max_features,
                "xgboost_available": self._sdk_installed("xgboost"),
                "models_directory_configured": bool(str(ml_config.model_storage_path)),
            },
        }

    async def summary(self, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any]:
        """Return overview aggregates for the landing page.

        Args:
            user_id: If provided and not admin, only aggregate records owned by this user.
            is_admin: If True, aggregate all records regardless of ownership.
        """
        rules = self.rule_engine.list_rules()
        ml = self.models_status()["ml"]
        history = await self.history(user_id=user_id, is_admin=is_admin)

        # Get total count from MongoDB (not bounded by MAX_HISTORY)
        if user_id is not None and not is_admin:
            # For user-scoped summary, we need to count user's records
            from pymongo.errors import PyMongoError
            from q_guardian.exceptions.base import DatabaseError
            try:
                total_stored = await self._history.collection.count_documents({"user_id": user_id})
            except PyMongoError as exc:
                logger.error("history_count_failed", error=str(exc))
                raise DatabaseError(
                    message="Failed to count analysis history",
                    details={"operation": "count"},
                ) from exc
        else:
            total_stored = await self._history.count_total()

        # Decision distribution from full MongoDB collection (not just displayed history)
        decision_dist = await self._history.decision_distribution()

        return {
            "components": self.components(),
            "rules": {
                "total": len(rules),
                "enabled": sum(1 for rule in rules if rule.enabled),
            },
            "ml": ml,
            "quantum": self.models_status()["quantum"],
            "inference": inference_summary(history),
            "history": {
                "displayed": len(history),
                "total_stored": total_stored,
                "blocked": decision_dist.get("blocked", 0),
                "review": decision_dist.get("review", 0),
                "warn": decision_dist.get("warn", 0),
                "allowed": decision_dist.get("allowed", 0),
            },
        }

    def research(self) -> dict[str, Any]:
        """Return a read-only snapshot of research artifacts on disk."""
        return research_snapshot()

    async def ml_readiness(self) -> dict[str, Any]:
        """Explicit ML availability for the readiness probe.

        Attempts the (cached, integrity-checked) model load so a missing or corrupt bundle is
        reported before the first scan. Never raises, and never exposes paths or exception text.
        """
        config = self._plugin.ml_config
        policy = config.degraded_policy
        engine = self._plugin.inference_engine
        detectors: list[dict[str, Any]] = []
        failed = 0
        partial = False
        reasons: list[str] = []

        if not config.enabled:
            status = MLStatus.DISABLED
        elif engine.detector_count + engine.classifier_count == 0:
            declared = self._plugin.ml_declared_unavailable
            status = MLStatus.UNAVAILABLE if declared else MLStatus.NOT_CONFIGURED
            if declared:
                reasons.append(declared)
        else:
            for detector in engine._detectors:
                try:
                    ensure = getattr(detector, "ensure_ready", None)
                    health = await ensure() if ensure is not None else detector.health()
                except Exception:
                    logger.error("ml_readiness_probe_failed", exc_info=True)
                    health = {
                        "status": "unavailable",
                        "loaded": False,
                        "reason_code": ML_DETECTOR_ERROR,
                    }
                state = str(health.get("status", "unavailable"))
                loaded = bool(health.get("loaded", False))
                code = str(health.get("reason_code") or "")
                if state == "healthy":
                    outcome = "ok"
                elif loaded:  # running, but a provider (e.g. quantum) is out
                    outcome = "degraded"
                    partial = True
                    reasons.append(code or ML_PROVIDER_FAILED)
                else:
                    outcome = "unavailable"
                    failed += 1
                    reasons.append(code or ML_MODEL_NOT_FOUND)
                detectors.append(
                    {
                        "name": str(getattr(detector, "name", "unknown")),
                        "status": outcome,
                        "reason_code": code,
                    }
                )
            if failed and failed >= len(detectors) and not engine.classifier_count:
                status = MLStatus.UNAVAILABLE
            elif failed or partial:
                status = MLStatus.DEGRADED
            else:
                status = MLStatus.AVAILABLE

        degraded = status in (MLStatus.DEGRADED, MLStatus.UNAVAILABLE)
        rejects = status == MLStatus.UNAVAILABLE and policy.unavailable_action == "reject"
        return {
            "ml_status": status.value,
            "degraded": degraded,
            # Not ready only when the configured policy would answer scans with HTTP 503.
            "accepting_scans": not rejects,
            "reason_codes": list(dict.fromkeys(reasons)),
            "detectors": detectors,
            "degraded_policy": policy.model_dump(),
        }

    @property
    def _ml_registered(self) -> bool:
        """True when a detector or classifier is registered (says nothing about being loaded)."""
        return (
            self._plugin.inference_engine.detector_count
            + self._plugin.inference_engine.classifier_count
        ) > 0

    def _ml_state(self) -> str:
        """One of ``disabled`` / ``not_registered`` / ``registered`` / ``loaded``.

        ``disabled`` is the configuration; the others are what is registered and loaded right now.
        A model is ``loaded`` only when a registered detector holds one in memory.
        """
        if not self._plugin.ml_config.enabled:
            return "disabled"
        if not self._ml_registered:
            return "not_registered"
        detectors = list(self._plugin.inference_engine._detectors)
        if any(
            d.runtime_status()["state"] == "loaded"
            for d in detectors
            if hasattr(d, "runtime_status")
        ):
            return "loaded"
        return "registered"

    @staticmethod
    def _component_detail(component: dict[str, Any], rule_count: int, ml_state: str) -> str:
        if component["id"] == "rules":
            return f"Built-in and custom detection rules ({rule_count} registered)"
        if component["id"] == "ml":
            return f"{_ML_COMPONENT_BASE} ({_ML_COMPONENT_NOTE[ml_state]})"
        if component["id"] == "policy":
            return "Advanced policy evaluation with default-deny semantics"
        return str(component["detail"])

    @staticmethod
    def _sdk_installed(module: str) -> bool:
        return not module or importlib.util.find_spec(module) is not None


@lru_cache(maxsize=1)
def get_analysis_service() -> AnalysisService:
    """Return the shared AnalysisService singleton.

    Cached so every API endpoint and the console UI observe the same
    pipeline instance and the same persistent scan history.
    """
    return AnalysisService()


def _is_secret_key_configured(settings: SecuritySettings) -> bool:
    """Return True when a non-default secret key is configured."""
    value = settings.secret_key
    return bool(value) and value != "change-me-to-a-random-secret-key"


def _safe_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively drop any key that must never be exposed."""
    return {key: _safe_value(value) for key, value in payload.items() if _is_safe_key(key)}


def _safe_value(value: Any) -> Any:
    if isinstance(value, dict):
        return _safe_dict(value)
    if isinstance(value, list):
        return [_safe_value(item) for item in value]
    return value


def _is_safe_key(key: str) -> bool:
    """Return False for keys that must never be exposed.

    Drops secret-bearing keys (secret key, tokens, passwords, …) as well as
    keys that represent internal filesystem paths (``*_path`` / ``*_dir``),
    matching the documented promise that paths are only surfaced as
    presence/absence booleans.
    """
    lowered = key.lower()
    is_secret = any(redacted in lowered for redacted in _REDACTED_KEYS)
    is_path = lowered in {"path", "dir"} or lowered.endswith(("_path", "_dir"))
    return not is_secret and not is_path
