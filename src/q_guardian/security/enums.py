"""Enumerations for the Prompt Security Engine."""

from __future__ import annotations

from enum import StrEnum


class PromptSeverity(StrEnum):
    """Severity level of a prompt finding."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PromptCategory(StrEnum):
    """Category of detected prompt issue."""

    PROMPT_INJECTION = "prompt_injection"
    JAILBREAK = "jailbreak"
    ROLE_MANIPULATION = "role_manipulation"
    SYSTEM_PROMPT_LEAK = "system_prompt_leak"
    DATA_EXFILTRATION = "data_exfiltration"
    EXCESSIVE_ENCODING = "excessive_encoding"
    SUSPICIOUS_FORMATTING = "suspicious_formatting"
    OVERSIZED_PROMPT = "oversized_prompt"
    MALFORMED_INPUT = "malformed_input"
    HOMOGLYPH = "homoglyph"
    ENCODING = "encoding"
    UNKNOWN = "unknown"


class PromptDecision(StrEnum):
    """Security decision for a prompt."""

    ALLOW = "allow"
    WARN = "warn"
    REVIEW = "review"
    BLOCK = "block"


class RiskTier(StrEnum):
    """Graded risk band, finer-grained than the allow/warn/review/block verdict.

    Lets the console and API show *how* benign or dangerous a prompt is instead of
    collapsing every result to "safe" or "danger".
    """

    BENIGN = "benign"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


def classify_risk_tier(decision: PromptDecision | str, risk_score: float) -> RiskTier:
    """Map a decision + risk score to a graded :class:`RiskTier`.

    The decision carries the verdict; the score refines it into a band so a
    borderline-but-allowed prompt reads "low", not "benign", and a blocked prompt
    can still be distinguished as "high" vs "critical".
    """
    try:
        verdict = PromptDecision(str(decision))
    except ValueError:
        verdict = PromptDecision.ALLOW
    score = max(0.0, min(1.0, float(risk_score)))

    if verdict == PromptDecision.BLOCK:
        return RiskTier.CRITICAL if score >= 0.85 else RiskTier.HIGH
    if verdict == PromptDecision.REVIEW:
        return RiskTier.HIGH if score >= 0.6 else RiskTier.MODERATE
    if verdict == PromptDecision.WARN:
        return RiskTier.MODERATE if score >= 0.5 else RiskTier.LOW
    # ALLOW
    return RiskTier.LOW if score >= 0.2 else RiskTier.BENIGN


class ValidationStatus(StrEnum):
    """Result of prompt validation."""

    VALID = "valid"
    INVALID = "invalid"
    WARNING = "warning"
