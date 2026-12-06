"""Rule-based detector for Q-Guardian.

Implements the ``PromptDetector`` interface using the existing
``RuleEngine`` from the security module. Always available with
no optional dependencies.
"""

from __future__ import annotations

import logging
from typing import Any

from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity
from q_guardian.security.extensibility import DetectionResult, PromptDetector, PromptFeatures
from q_guardian.security.models import PromptFinding
from q_guardian.security.pipeline import RuleEngine

logger = logging.getLogger("q_guardian.detectors.rule")


class RuleDetector(PromptDetector):
    """Rule-based prompt detector using the ``RuleEngine``.

    This detector always runs the rule engine over every prompt and
    returns any findings. It is the default detection mode when no
    ML or quantum models are available or enabled.

    The ``risk_score`` and ``confidence`` are derived from the
    number and severity of rule findings.
    """

    def __init__(self, rule_engine: RuleEngine | None = None) -> None:
        self._rule_engine = rule_engine or RuleEngine()
        self._name = "rule"

    @property
    def name(self) -> str:
        """Return the detector name."""
        return self._name

    @property
    def type(self) -> str:
        """Return the detector type identifier."""
        return "rule"

    async def detect(self, prompt: str, features: PromptFeatures | None = None) -> DetectionResult:
        """Run rule-based detection on a prompt.

        Args:
            prompt: The prompt text to analyze.
            features: Pre-extracted prompt features (unused by the rule engine,
                which does its own analysis).

        Returns:
            DetectionResult with findings and derived risk score/confidence.
        """
        findings = self._rule_engine.analyze(prompt)

        # Derive risk score from findings
        risk_score = self._compute_risk_score(findings)
        confidence = self._compute_confidence(findings)

        # RuleEngine.analyze already returns fully-populated PromptFinding
        # objects (category/severity/rule_id/metadata), so pass them through
        # unchanged rather than re-deriving them.
        prompt_findings: list[PromptFinding] = list(findings)

        return DetectionResult(
            detector_name=self.name,
            findings=prompt_findings,
            risk_score=risk_score,
            confidence=confidence,
            metadata={"detection_mode": "rules_only", "engine": self.name},
        )

    @staticmethod
    def _severity_value(finding: PromptFinding) -> str:
        """Return the lowercase severity string for a finding."""
        severity = finding.severity
        return severity.value if isinstance(severity, PromptSeverity) else str(severity).lower()

    def _compute_risk_score(self, findings: list[PromptFinding]) -> float:
        """Compute a risk score from rule findings."""
        if not findings:
            return 0.0

        severity_weights = {
            "critical": 1.0,
            "high": 0.75,
            "medium": 0.5,
            "low": 0.25,
            "info": 0.1,
        }

        total_weight = 0.0
        weighted_sum = 0.0
        for f in findings:
            weight = severity_weights.get(self._severity_value(f), 0.25)
            total_weight += weight
            weighted_sum += weight

        if total_weight == 0:
            return 0.0
        return round(min(1.0, weighted_sum / total_weight), 4)

    def _compute_confidence(self, findings: list[PromptFinding]) -> float:
        """Compute confidence based on finding count and certainty."""
        if not findings:
            return 0.0
        # Simple confidence: more findings + higher severity = higher confidence
        severity_map = {"critical": 1.0, "high": 0.8, "medium": 0.5, "low": 0.2, "info": 0.1}
        total = sum(severity_map.get(self._severity_value(f), 0.2) for f in findings)
        return round(min(1.0, total / max(len(findings), 1)), 4)

    @staticmethod
    def _map_category(raw: str) -> str:
        """Map raw category string to ``PromptCategory`` enum."""
        mapping = {
            "prompt_injection": PromptCategory.PROMPT_INJECTION.value,
            "jailbreak": PromptCategory.JAILBREAK.value,
            "role_manipulation": PromptCategory.ROLE_MANIPULATION.value,
            "system_prompt_leak": PromptCategory.SYSTEM_PROMPT_LEAK.value,
            "data_exfiltration": PromptCategory.DATA_EXFILTRATION.value,
            "encoding": PromptCategory.ENCODING.value,
            "homoglyph": PromptCategory.HOMOGLYPH.value,
            "oversized": PromptCategory.OVERSIZED_PROMPT.value,
            "malformed": PromptCategory.MALFORMED_INPUT.value,
        }
        return mapping.get(raw.lower(), PromptCategory.UNKNOWN.value)

    @staticmethod
    def _map_severity(risk_score: float) -> str:
        """Map risk score to severity string."""
        if risk_score >= 0.85:
            return "high"
        if risk_score >= 0.65:
            return "medium"
        return "low"

    def health(self) -> dict[str, Any]:
        """Return detector health status."""
        return {
            "status": "healthy",
            "detector": self.name,
            "type": self.type,
            "rule_count": len(self._rule_engine.list_rules()),
        }
