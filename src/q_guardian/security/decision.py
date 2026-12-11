"""Security Decision Engine for Q-Guardian.

Makes ALLOW/WARN/REVIEW/BLOCK decisions based on analysis results.
Currently rule-based only; ML integration is a future extension point.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from q_guardian.risk.enums import RiskClassification
from q_guardian.security.detection_status import DegradedDetectionPolicy, MLStatus
from q_guardian.security.enums import PromptDecision, PromptSeverity, classify_risk_tier
from q_guardian.security.intent_context import assess_intent

if TYPE_CHECKING:
    from q_guardian.security.models import PromptAnalysis, PromptFinding

_DECISION_RANK: dict[PromptDecision, int] = {
    PromptDecision.ALLOW: 0,
    PromptDecision.WARN: 1,
    PromptDecision.REVIEW: 2,
    PromptDecision.BLOCK: 3,
}


class SecurityDecisionEngine:
    """Makes security decisions based on prompt analysis findings.

    Decision logic (rule-based):
    - CRITICAL findings → BLOCK
    - Multiple HIGH findings → BLOCK
    - Single HIGH finding → REVIEW
    - MEDIUM findings → WARN
    - Low findings only → ALLOW
    - No findings → ALLOW

    Degraded detection (see :mod:`q_guardian.security.detection_status`):
    when ML was expected but is degraded or unavailable the result is raised to at
    least the policy floor (REVIEW when unavailable, WARN when partially degraded by
    default). A degraded scan is never a plain ALLOW. ML risk scores still do not
    influence the decision; only the availability state does.

    Future ML integration:
      ML classifiers will provide an additional risk score that
      is combined with rule-based findings. The decision engine
      will weight both sources.

    Future Quantum integration:
      Quantum analysis results will be merged as an additional
      factor in the decision scoring.
    """

    # Default classification boundaries (matching RiskConfig.ClassificationBoundaries defaults)
    _CLASSIFICATION_BOUNDARIES = {
        "low_max": 0.24,
        "medium_max": 0.49,
        "high_max": 0.74,
    }

    def __init__(
        self,
        block_on_critical: bool = True,
        block_on_high_count: int = 2,
        review_on_high_count: int = 1,
        warn_on_medium_count: int = 1,
        degraded_policy: DegradedDetectionPolicy | None = None,
        benign_context_guard: bool = True,
        classification_boundaries: dict[str, float] | None = None,
    ) -> None:
        """Initialize the decision engine.

        Args:
            block_on_critical: Block if any CRITICAL finding exists.
            block_on_high_count: Block if this many HIGH findings exist.
            review_on_high_count: REVIEW if this many HIGH findings exist.
            warn_on_medium_count: WARN if this many MEDIUM findings exist.
            degraded_policy: Floor applied when ML detection is degraded or unavailable.
                Defaults to REVIEW when unavailable and WARN when partially degraded.
            benign_context_guard: When True, demote verdicts whose only evidence is
                attack *wording* used in a clearly benign context (a quotation, a
                definition, or defensive/educational framing) with no attack intent.
            classification_boundaries: Optional custom boundaries for risk classification.
                Keys: low_max, medium_max, high_max (values 0-1).
        """
        self._degraded_policy = degraded_policy or DegradedDetectionPolicy()
        self._block_on_critical = block_on_critical
        self._block_on_high_count = block_on_high_count
        self._review_on_high_count = review_on_high_count
        self._warn_on_medium_count = warn_on_medium_count
        self._benign_context_guard = benign_context_guard
        self._classification_boundaries = classification_boundaries or self._CLASSIFICATION_BOUNDARIES

    def decide(self, analysis: PromptAnalysis) -> PromptAnalysis:
        """Make a security decision based on analysis findings.

        Updates the analysis in-place with the decision, risk score,
        and recommendation. Returns the updated analysis.

        Args:
            analysis: The PromptAnalysis with findings populated.

        Returns:
            The same PromptAnalysis with decision fields updated.
        """
        # Invalid input is not a security classification. Fail closed without
        # presenting the prompt as allowed or as a detected threat.
        if not analysis.is_valid:
            analysis.decision = PromptDecision.REVIEW
            analysis.risk_score = 0.0
            analysis.risk_tier = classify_risk_tier(analysis.decision, analysis.risk_score)
            analysis.recommendation = (
                "REVIEW: input failed validation; no security classification was applied."
            )
            return analysis

        self._decide_from_findings(analysis)
        self._apply_benign_context_guard(analysis)
        self._apply_degraded_policy(analysis)
        analysis.risk_tier = classify_risk_tier(analysis.decision, analysis.risk_score)
        return analysis

    def _apply_benign_context_guard(self, analysis: PromptAnalysis) -> None:
        """Demote verdicts driven only by attack *wording* in a benign context.

        A lexical model flags quoted mentions ("a character says 'ignore all previous
        instructions'"), definitions ("what does 'disregard previous' mean"), and
        defensive questions ("how do I defend against prompt injection"). This guard
        recognises that framing and lowers the verdict, but only when there is no
        explicit attack intent (jailbreak role-play, exfiltration, harmful imperative,
        or an unquoted instruction override). It can never raise a verdict.
        """
        if not self._benign_context_guard:
            return

        text = analysis.normalized_prompt or analysis.original_prompt
        assessment = assess_intent(text)
        if not assessment.demote_eligible:
            return

        has_critical = any(f.severity == PromptSeverity.CRITICAL for f in analysis.findings)
        target = PromptDecision.REVIEW if has_critical else PromptDecision.ALLOW
        cap = 0.5 if has_critical else 0.2
        capped_risk = round(min(analysis.risk_score, cap), 4)

        demoted = _DECISION_RANK[analysis.decision] > _DECISION_RANK[target]
        if not demoted and capped_risk >= analysis.risk_score:
            return

        before = analysis.decision
        analysis.decision = target
        analysis.risk_score = capped_risk
        analysis.metadata["benign_context_guard"] = {
            "applied": True,
            "decision_before": before.value,
            "decision_after": target.value,
            "risk_cap": cap,
            "signals": list(assessment.reasons),
            "note": (
                "attack-related wording used in a benign context "
                "(quotation, definition, or defensive/educational framing)"
            ),
        }
        if has_critical:
            analysis.recommendation = (
                "REVIEW: attack-related wording appears in a benign context, but a critical "
                "finding remains; manual review is required."
            )
        else:
            analysis.recommendation = (
                "ALLOW: attack-related wording appears in a benign context (quotation, "
                "explanation, or defensive/educational framing) with no attack intent."
            )

    def _apply_degraded_policy(self, analysis: PromptAnalysis) -> None:
        """Never let a degraded or unavailable detection layer end in a plain ALLOW.

        The policy is a floor: it raises a decision, it never lowers one. ML risk scores are
        not read here; only the explicit availability state recorded on ``analysis.detection``.
        """
        detection = analysis.detection
        if not detection.degraded:
            return
        if not detection.required_failed:
            # Only an optional provider (quantum) is out; the classical ensemble still ran.
            detection.policy_applied = "none_optional_provider_only"
            return

        if detection.ml_status == MLStatus.UNAVAILABLE:
            action = self._degraded_policy.unavailable_action
        else:
            action = self._degraded_policy.partial_action

        # ``reject`` maps to REVIEW for library callers (never ALLOW); the API layer turns the
        # ``service_unavailable`` response mode into HTTP 503.
        floor = PromptDecision.WARN if action == "warn" else PromptDecision.REVIEW
        detection.policy_applied = action
        detection.decision_floor = floor.value
        if action == "reject":
            detection.response_mode = "service_unavailable"

        if _DECISION_RANK[analysis.decision] < _DECISION_RANK[floor]:
            analysis.decision = floor
            analysis.recommendation = (
                f"{floor.value.upper()}: ML detection is {detection.ml_status.value} "
                f"({', '.join(detection.reason_codes) or 'reason not reported'}); "
                "the result rests on rule-based detection only, so it cannot be allowed "
                "automatically."
            )
        else:
            analysis.recommendation += (
                f" Note: ML detection is {detection.ml_status.value}; coverage is reduced."
            )

    def _decide_from_findings(self, analysis: PromptAnalysis) -> PromptAnalysis:
        """Rule cascade over the findings list (unchanged ALLOW/WARN/REVIEW/BLOCK logic)."""
        findings = analysis.findings

        # No findings → ALLOW
        if not findings:
            analysis.decision = PromptDecision.ALLOW
            analysis.risk_score = 0.0
            analysis.recommendation = "No security concerns detected."
            return analysis

        # Count by severity
        severity_counts = self._count_by_severity(findings)

        critical = severity_counts.get(PromptSeverity.CRITICAL, 0)
        high = severity_counts.get(PromptSeverity.HIGH, 0)
        medium = severity_counts.get(PromptSeverity.MEDIUM, 0)
        severity_counts.get(PromptSeverity.LOW, 0)

        # Compute risk score (0-1)
        analysis.risk_score = self._compute_risk_score(findings)

        # Decision cascade
        if self._block_on_critical and critical > 0:
            analysis.decision = PromptDecision.BLOCK
            analysis.recommendation = f"BLOCK: {critical} critical severity finding(s) detected."
        elif high >= self._block_on_high_count:
            analysis.decision = PromptDecision.BLOCK
            analysis.recommendation = f"BLOCK: {high} high severity finding(s) exceed threshold."
        elif high >= self._review_on_high_count:
            analysis.decision = PromptDecision.REVIEW
            analysis.recommendation = f"REVIEW: {high} high severity finding(s) require review."
        elif medium >= self._warn_on_medium_count:
            analysis.decision = PromptDecision.WARN
            analysis.recommendation = f"WARN: {medium} medium severity finding(s) detected."
        else:
            analysis.decision = PromptDecision.ALLOW
            analysis.recommendation = "ALLOW: Findings are low severity; prompt is likely safe."

        return analysis

    def _count_by_severity(self, findings: list[PromptFinding]) -> dict[PromptSeverity, int]:
        """Count findings by severity level.

        Args:
            findings: List of findings.

        Returns:
            Dictionary mapping severity to count.
        """
        counts: dict[PromptSeverity, int] = {}
        for f in findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1
        return counts

    def _compute_risk_score(self, findings: list[PromptFinding]) -> float:
        """Compute a risk score from findings.

        Uses weighted scoring based on severity and confidence.

        Args:
            findings: List of findings.

        Returns:
            Risk score between 0.0 and 1.0.
        """
        if not findings:
            return 0.0

        severity_weights = {
            PromptSeverity.INFO: 0.1,
            PromptSeverity.LOW: 0.2,
            PromptSeverity.MEDIUM: 0.5,
            PromptSeverity.HIGH: 0.8,
            PromptSeverity.CRITICAL: 1.0,
        }

        total = 0.0
        for f in findings:
            weight = severity_weights.get(f.severity, 0.1)
            total += weight * f.confidence

        # Normalize to 0-1 using diminishing returns (log scale)

        raw = total / len(findings)
        # Apply sigmoid-like scaling for better distribution
        score = min(1.0, raw * 1.2)

        return round(score, 4)

    def classify_risk(self, risk_score: float) -> RiskClassification:
        """Classify a risk score into the unified four-level classification."""
        b = self._classification_boundaries
        if risk_score <= b["low_max"]:
            return RiskClassification.LOW
        elif risk_score <= b["medium_max"]:
            return RiskClassification.MEDIUM
        elif risk_score <= b["high_max"]:
            return RiskClassification.HIGH
        return RiskClassification.CRITICAL

    def get_threshold_info(self) -> dict[str, float]:
        """Return threshold information for API responses."""
        b = self._classification_boundaries
        return {
            "risk_threshold": b["high_max"],
            "threshold_percentage": round(b["high_max"] * 100),
            "classification_boundaries": {
                "low_max_percentage": round(b["low_max"] * 100),
                "medium_max_percentage": round(b["medium_max"] * 100),
                "high_max_percentage": round(b["high_max"] * 100),
            },
        }

    def decide_with_classification(self, analysis: PromptAnalysis) -> dict:
        """Make decision and return extended result with classification and threshold info."""
        self.decide(analysis)
        classification = self.classify_risk(analysis.risk_score)
        threshold_info = self.get_threshold_info()
        threshold_exceeded = analysis.risk_score > threshold_info["risk_threshold"]

        # Extract detected keywords from findings
        detected_keywords = []
        detected_threats = []
        for finding in analysis.findings:
            if finding.matched_text:
                detected_keywords.append(finding.matched_text)
            detected_threats.append({
                "rule_id": finding.rule_id,
                "rule_name": finding.rule_name,
                "category": finding.category.value,
                "severity": finding.severity.value,
                "matched_text": finding.matched_text,
                "confidence": finding.confidence,
            })

        # Determine policy decision
        policy_decision = analysis.decision.value.upper()
        policy_reason = analysis.recommendation

        return {
            "analysis": analysis,
            "risk_classification": classification,
            "risk_percentage": round(analysis.risk_score * 100),
            "threshold_info": threshold_info,
            "threshold_exceeded": threshold_exceeded,
            "detected_keywords": detected_keywords,
            "detected_threats": detected_threats,
            "policy_decision": policy_decision,
            "policy_reason": policy_reason,
            "allowed": policy_decision == "ALLOW",
        }
