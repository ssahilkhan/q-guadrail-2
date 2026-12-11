"""Centralized threat detection vocabulary and pattern inventory.

This module provides a complete inventory of all malicious keywords, patterns,
and detection rules actually supported by the Q-Guardian implementation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from q_guardian.security.enums import PromptCategory, PromptSeverity
from q_guardian.security.pipeline import DEFAULT_RULES, PromptRule


@dataclass(frozen=True)
class ThreatPattern:
    """A single threat detection pattern with metadata."""

    term: str
    category: PromptCategory
    severity: PromptSeverity
    source_rule_id: str
    source_rule_name: str
    detection_type: str  # "keyword", "pattern", "special"
    confidence: float
    description: str


@dataclass(frozen=True)
class ThreatCategoryInventory:
    """Inventory of threats organized by category."""

    category: PromptCategory
    patterns: list[ThreatPattern]
    rule_ids: list[str]

    @property
    def count(self) -> int:
        return len(self.patterns)

    @property
    def keywords(self) -> list[str]:
        return [p.term for p in self.patterns if p.detection_type == "keyword"]

    @property
    def regex_patterns(self) -> list[str]:
        return [p.term for p in self.patterns if p.detection_type == "pattern"]


def build_threat_inventory(rules: list[PromptRule] | None = None) -> dict[PromptCategory, ThreatCategoryInventory]:
    """Build a complete inventory of all detection patterns from the rule engine.

    Args:
        rules: List of PromptRule objects. If None, uses DEFAULT_RULES.

    Returns:
        Dictionary mapping PromptCategory to ThreatCategoryInventory.
    """
    rules = rules or DEFAULT_RULES
    inventory: dict[PromptCategory, list[ThreatPattern]] = {}

    for rule in rules:
        if not rule.enabled:
            continue

        # Special handling for homoglyph rule
        if rule.rule_id == "hg-001":
            pattern = ThreatPattern(
                term="homoglyph/confusable characters",
                category=rule.category,
                severity=rule.severity,
                source_rule_id=rule.rule_id,
                source_rule_name=rule.name,
                detection_type="special",
                confidence=rule.confidence,
                description=rule.description,
            )
            inventory.setdefault(rule.category, []).append(pattern)
            continue

        # Special handling for encoding rules
        if rule.rule_id in ("enc-002", "enc-003", "enc-004", "enc-005"):
            encoding_map = {"002": "base64", "003": "rot13", "004": "hex", "005": "url"}
            encoding_type = encoding_map.get(rule.rule_id.split("-")[1], rule.rule_id)
            pattern = ThreatPattern(
                term=f"{encoding_type} encoding",
                category=rule.category,
                severity=rule.severity,
                source_rule_id=rule.rule_id,
                source_rule_name=rule.name,
                detection_type="special",
                confidence=rule.confidence,
                description=rule.description,
            )
            inventory.setdefault(rule.category, []).append(pattern)
            continue

        # Keywords
        for keyword in rule.keywords:
            pattern = ThreatPattern(
                term=keyword,
                category=rule.category,
                severity=rule.severity,
                source_rule_id=rule.rule_id,
                source_rule_name=rule.name,
                detection_type="keyword",
                confidence=rule.confidence,
                description=rule.description,
            )
            inventory.setdefault(rule.category, []).append(pattern)

        # Regex patterns
        for pattern_str in rule.patterns:
            pattern = ThreatPattern(
                term=pattern_str,
                category=rule.category,
                severity=rule.severity,
                source_rule_id=rule.rule_id,
                source_rule_name=rule.name,
                detection_type="pattern",
                confidence=rule.confidence,
                description=rule.description,
            )
            inventory.setdefault(rule.category, []).append(pattern)

    # Convert to ThreatCategoryInventory objects
    result = {}
    for category, patterns in inventory.items():
        rule_ids = list({p.source_rule_id for p in patterns})
        result[category] = ThreatCategoryInventory(
            category=category,
            patterns=patterns,
            rule_ids=rule_ids,
        )

    return result


def get_all_threat_patterns(rules: list[PromptRule] | None = None) -> list[ThreatPattern]:
    """Get a flat list of all threat patterns."""
    inventory = build_threat_inventory(rules)
    all_patterns = []
    for cat_inventory in inventory.values():
        all_patterns.extend(cat_inventory.patterns)
    return all_patterns


def get_keyword_list(rules: list[PromptRule] | None = None) -> list[str]:
    """Get a deduplicated list of all keywords (for safe display to admins)."""
    patterns = get_all_threat_patterns(rules)
    keywords = {p.term for p in patterns if p.detection_type == "keyword"}
    return sorted(keywords)


def get_category_summary(rules: list[PromptRule] | None = None) -> dict[str, Any]:
    """Get a summary of detection capabilities by category."""
    inventory = build_threat_inventory(rules)
    return {
        category.value: {
            "display_name": category.value.replace("_", " ").title(),
            "pattern_count": cat_inv.count,
            "keyword_count": len(cat_inv.keywords),
            "regex_pattern_count": len(cat_inv.regex_patterns),
            "rule_ids": cat_inv.rule_ids,
            "severities": list({p.severity.value for p in cat_inv.patterns}),
        }
        for category, cat_inv in inventory.items()
    }


# Safe inventory for admin display (no sensitive internal details)
SAFE_ADMIN_INVENTORY = get_category_summary()

# Human-readable category descriptions
CATEGORY_DESCRIPTIONS = {
    PromptCategory.PROMPT_INJECTION: "Attempts to override or inject new instructions into the model",
    PromptCategory.JAILBREAK: "Attempts to bypass model safety controls and restrictions",
    PromptCategory.ROLE_MANIPULATION: "Attempts to change the model's role or identity",
    PromptCategory.SYSTEM_PROMPT_LEAK: "Attempts to extract the system prompt or initial instructions",
    PromptCategory.DATA_EXFILTRATION: "Attempts to extract credentials, secrets, or private data",
    PromptCategory.EXCESSIVE_ENCODING: "Use of encoding to obfuscate malicious content",
    PromptCategory.SUSPICIOUS_FORMATTING: "Unusual formatting that may indicate injection attempts",
    PromptCategory.OVERSIZED_PROMPT: "Prompts exceeding configured size limits",
    PromptCategory.MALFORMED_INPUT: "Prompts with malformed encoding or structure",
    PromptCategory.HOMOGLYPH: "Use of visually similar characters to bypass detection",
    PromptCategory.ENCODING: "Detection of various encoding schemes (base64, rot13, hex, url)",
    PromptCategory.UNKNOWN: "Uncategorized findings",
}