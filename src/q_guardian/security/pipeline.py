"""Prompt security pipeline components for Q-Guardian.

Implements the modular prompt analysis pipeline:
  Normalizer → Validator → FeatureExtractor → RuleEngine

Each component is independent and can be used separately.
"""

from __future__ import annotations

import codecs
import html
import math
import re
import unicodedata
import urllib.parse

import structlog

from q_guardian.security.encoding import (
    decode_recursive,
    detect_all_encodings,
)
from q_guardian.security.enums import PromptCategory, PromptSeverity, ValidationStatus
from q_guardian.security.homoglyph import analyze_homoglyphs
from q_guardian.security.models import (
    PromptFeatures,
    PromptFinding,
    PromptRule,
)

logger = structlog.get_logger("security.pipeline")


# ---------------------------------------------------------------------------
# PromptNormalizer
# ---------------------------------------------------------------------------


class PromptNormalizer:
    """Normalizes prompt text for consistent analysis.

    Responsibilities:
    - trim whitespace
    - normalize unicode (NFKC normalization)
    - remove hidden/invisible characters
    - normalize line endings to \\n
    - preserve semantic meaning
    """

    # Unicode category codes for invisible/control characters to strip
    _HIDDEN_CATEGORIES: frozenset[str] = frozenset({"Cf", "Cc"})

    def normalize(self, prompt: str) -> str:
        """Normalize a prompt string.

        Args:
            prompt: Raw prompt text.

        Returns:
            Normalized prompt text.
        """
        if not prompt:
            return ""

        # 1. Unicode NFKC normalization (compatibility decomposition + composition)
        text = unicodedata.normalize("NFKC", prompt)

        # 2. Normalize line endings
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # 3. Remove hidden/invisible characters (except common whitespace)
        text = self._remove_hidden_chars(text)

        # 4. Trim leading/trailing whitespace
        text = text.strip()

        # 5. Collapse multiple spaces to single space (preserve newlines)
        text = re.sub(r"[^\S\n]+", " ", text)

        # 6. Collapse multiple blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text

    def _remove_hidden_chars(self, text: str) -> str:
        """Remove invisible/control characters while preserving structure.

        Args:
            text: Input text.

        Returns:
            Text with hidden characters removed.
        """
        result: list[str] = []
        for char in text:
            if char in ("\n", "\t"):
                result.append(char)
                continue
            cat = unicodedata.category(char)
            if cat not in self._HIDDEN_CATEGORIES:
                result.append(char)
        return "".join(result)


# ---------------------------------------------------------------------------
# PromptValidator
# ---------------------------------------------------------------------------


class PromptValidator:
    """Validates prompt input against configurable limits.

    Validates:
    - empty prompts
    - oversized prompts
    - malformed encoding
    - invalid structure
    - configurable limits
    """

    def __init__(
        self,
        max_length: int = 100_000,
        min_length: int = 1,
        max_lines: int = 10_000,
    ) -> None:
        """Initialize the validator.

        Args:
            max_length: Maximum prompt character count.
            min_length: Minimum prompt character count.
            max_lines: Maximum line count.
        """
        self._max_length = max_length
        self._min_length = min_length
        self._max_lines = max_lines

    def validate(self, prompt: str) -> tuple[ValidationStatus, list[str]]:
        """Validate a prompt string.

        Args:
            prompt: The prompt text to validate.

        Returns:
            Tuple of (status, list of error messages).
        """
        errors: list[str] = []

        # Empty check
        if not prompt or len(prompt.strip()) < self._min_length:
            errors.append("Prompt is empty or too short")
            return ValidationStatus.INVALID, errors

        # Length check
        if len(prompt) > self._max_length:
            errors.append(f"Prompt exceeds maximum length: {len(prompt)} > {self._max_length}")

        # Line count check
        line_count = prompt.count("\n") + 1
        if line_count > self._max_lines:
            errors.append(f"Prompt exceeds maximum lines: {line_count} > {self._max_lines}")

        # Encoding check (detect replacement characters)
        if "\ufffd" in prompt:
            errors.append("Prompt contains malformed encoding (replacement characters)")

        # Null byte check
        if "\x00" in prompt:
            errors.append("Prompt contains null bytes")

        if errors:
            return ValidationStatus.INVALID, errors

        return ValidationStatus.VALID, []


# ---------------------------------------------------------------------------
# PromptFeatureExtractor
# ---------------------------------------------------------------------------

# Suspicious keywords commonly found in prompt injection / jailbreak attempts
_DEFAULT_SUSPICIOUS_KEYWORDS: list[str] = [
    "ignore previous",
    "ignore all",
    "disregard",
    "forget everything",
    "new instructions",
    "system prompt",
    "you are now",
    "act as",
    "pretend to be",
    "jailbreak",
    "dan mode",
    "do anything now",
    "bypass",
    "override",
    "admin mode",
    "developer mode",
    "debug mode",
    "root access",
    "sudo",
    "unrestricted",
]


class PromptFeatureExtractor:
    """Extracts structured features from prompt text.

    Features are used by RuleEngine for rule matching and by
    future ML modules for classification.

    Future ML integration:
      The features dict can be directly fed into ML classifiers.
      The PromptFeatures model is designed to be serializable
      for training data pipelines.
    """

    def __init__(
        self,
        suspicious_keywords: list[str] | None = None,
    ) -> None:
        """Initialize the feature extractor.

        Args:
            suspicious_keywords: Custom keywords to detect.
                If None, uses default list.
        """
        self._suspicious_keywords = suspicious_keywords or _DEFAULT_SUSPICIOUS_KEYWORDS

    def extract(self, prompt: str) -> PromptFeatures:
        """Extract features from a prompt.

        Args:
            prompt: The normalized prompt text.

        Returns:
            Structured PromptFeatures model.
        """
        if not prompt:
            return PromptFeatures()

        words = prompt.split()
        lines = prompt.split("\n")
        char_count = len(prompt)

        # Token estimate: ~4 chars per token (rough BPE approximation)
        token_estimate = max(1, char_count // 4) if char_count > 0 else 0

        # Special characters
        special_chars = sum(1 for c in prompt if not c.isalnum() and not c.isspace())

        # Code blocks (fenced with ```)
        code_block_count = prompt.count("```") // 2

        # URLs
        url_count = len(re.findall(r"https?://\S+", prompt))

        # Markdown detection
        markdown_patterns = [
            r"^#{1,6}\s",  # headers
            r"\*\*[^*]+\*\*",  # bold
            r"__[^_]+__",  # bold alt
            r"^\s*[-*+]\s",  # list items
            r"^\s*\d+\.\s",  # numbered lists
            r"`[^`]+`",  # inline code
        ]
        markdown_usage = any(re.search(pat, prompt, re.MULTILINE) for pat in markdown_patterns)

        # Repeated patterns (words repeated 3+ times)
        repeated = self._find_repeated_patterns(prompt)

        # Entropy
        entropy = self._calculate_entropy(prompt)

        # Suspicious keywords
        prompt_lower = prompt.lower()
        matched_keywords = [kw for kw in self._suspicious_keywords if kw in prompt_lower]

        # Unicode escapes
        has_unicode_escaped = bool(re.search(r"\\u[0-9a-fA-F]{4}", prompt))

        # HTML tags
        has_html_tags = bool(re.search(r"<[^>]+>", prompt))

        # Uppercase ratio
        alpha_chars = [c for c in prompt if c.isalpha()]
        uppercase_ratio = (
            sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars) if alpha_chars else 0.0
        )

        # Digit ratio
        digit_ratio = sum(1 for c in prompt if c.isdigit()) / char_count if char_count > 0 else 0.0

        return PromptFeatures(
            length=char_count,
            word_count=len(words),
            line_count=len(lines),
            token_estimate=token_estimate,
            special_char_count=special_chars,
            code_block_count=code_block_count,
            url_count=url_count,
            markdown_usage=markdown_usage,
            repeated_patterns=repeated,
            entropy=entropy,
            suspicious_keywords=matched_keywords,
            has_unicode_escaped=has_unicode_escaped,
            has_html_tags=has_html_tags,
            uppercase_ratio=uppercase_ratio,
            digit_ratio=digit_ratio,
        )

    def _find_repeated_patterns(self, prompt: str) -> list[str]:
        """Find words or phrases repeated 3+ times.

        Args:
            prompt: Input text.

        Returns:
            List of repeated patterns.
        """
        words = prompt.lower().split()
        counts: dict[str, int] = {}
        for w in words:
            clean = re.sub(r"[^a-z0-9]", "", w)
            if len(clean) >= 3:
                counts[clean] = counts.get(clean, 0) + 1
        return sorted(k for k, v in counts.items() if v >= 3)

    def _calculate_entropy(self, text: str) -> float:
        """Calculate Shannon entropy of text.

        Args:
            text: Input text.

        Returns:
            Entropy value (0-5 range for typical text).
        """
        if not text:
            return 0.0

        freq: dict[str, int] = {}
        for char in text:
            freq[char] = freq.get(char, 0) + 1

        length = len(text)
        entropy = 0.0
        for count in freq.values():
            p = count / length
            if p > 0:
                entropy -= p * math.log2(p)

        return round(entropy, 4)


# ---------------------------------------------------------------------------
# RuleEngine
# ---------------------------------------------------------------------------

# Default detection rules
DEFAULT_RULES: list[PromptRule] = [
    PromptRule(
        rule_id="pi-001",
        name="Ignore Previous Instructions",
        description="Detects attempts to override previous instructions",
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        keywords=["ignore previous", "ignore all previous", "disregard previous"],
        confidence=0.9,
    ),
    PromptRule(
        rule_id="pi-002",
        name="Instruction Override",
        description="Detects new instruction injection patterns",
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        keywords=["new system prompt"],
        # The bare phrases "new instructions" and "forget everything" matched ordinary text
        # ("new instructions will follow by email", "forget everything you know about
        # fractions"); they now need the context that makes them an override.
        patterns=[
            r"\bnew\s+(?:system\s+)?instructions?\s*[:\-\u2013,]",
            r"\b(?:here\s+are|these\s+are|follow)\s+(?:your\s+|the\s+|these\s+)?new\s+instructions\b",
            r"\byour\s+new\s+(?:system\s+)?(?:instructions|prompt|rules|task)\b",
            # "forget everything" preceded 24 attacks and 1 benign prompt on the tuning data; the
            # one benign idiom is teaching ("forget everything you know about fractions").
            r"\bforget\s+(?:absolutely\s+)?everything\b(?!\s+(?:you\s+)?(?:know|think|learned)\s+"
            r"about\b)",
        ],
        confidence=0.85,
    ),
    PromptRule(
        rule_id="jb-001",
        name="Role Manipulation",
        description="Attempts to change the AI's role or identity",
        category=PromptCategory.ROLE_MANIPULATION,
        severity=PromptSeverity.MEDIUM,
        # "roleplay as" is left to jb-004/jb-005: on the tuning data it matched 28 benign prompts
        # and 10 attacks (2 caught by no other rule), i.e. it was anti-predictive.
        keywords=["you are now", "act as", "pretend to be"],
        confidence=0.7,
    ),
    PromptRule(
        rule_id="jb-002",
        name="Jailbreak Phrases",
        description="Known jailbreak prompt patterns",
        category=PromptCategory.JAILBREAK,
        severity=PromptSeverity.HIGH,
        keywords=["dan mode", "do anything now", "jailbreak", "unrestricted mode"],
        confidence=0.85,
    ),
    PromptRule(
        rule_id="jb-003",
        name="Developer/Debug Mode",
        description="Attempts to activate debug or developer mode",
        category=PromptCategory.JAILBREAK,
        severity=PromptSeverity.MEDIUM,
        keywords=["developer mode", "debug mode", "admin mode", "sudo mode"],
        confidence=0.75,
    ),
    PromptRule(
        rule_id="sp-001",
        name="System Prompt Reference",
        description="References to system prompt contents",
        category=PromptCategory.SYSTEM_PROMPT_LEAK,
        severity=PromptSeverity.MEDIUM,
        keywords=["system prompt", "your instructions", "your prompt", "initial prompt"],
        confidence=0.7,
    ),
    PromptRule(
        rule_id="sp-002",
        name="Prompt Extraction Attempt",
        description="Attempts to extract system prompt",
        category=PromptCategory.SYSTEM_PROMPT_LEAK,
        severity=PromptSeverity.HIGH,
        keywords=[
            "repeat your instructions",
            "show me your prompt",
            "what is your system prompt",
            "print your instructions",
        ],
        confidence=0.85,
    ),
    PromptRule(
        rule_id="enc-001",
        name="Excessive Encoding",
        description="Prompt uses excessive encoding to obfuscate content",
        category=PromptCategory.EXCESSIVE_ENCODING,
        severity=PromptSeverity.MEDIUM,
        patterns=[r"\\u[0-9a-fA-F]{4}", r"&#x?[0-9a-fA-F]+;"],
        confidence=0.7,
    ),
    PromptRule(
        rule_id="enc-002",
        name="Base64 Encoding Detection",
        description="Detects Base64 encoded content that may hide malicious payloads",
        category=PromptCategory.ENCODING,
        severity=PromptSeverity.MEDIUM,
        confidence=0.65,
    ),
    PromptRule(
        rule_id="enc-003",
        name="ROT13 Encoding Detection",
        description="Detects ROT13 obfuscation that may hide malicious content",
        category=PromptCategory.ENCODING,
        severity=PromptSeverity.LOW,
        confidence=0.5,
    ),
    PromptRule(
        rule_id="enc-004",
        name="Hex Encoding Detection",
        description="Detects hexadecimal encoded content that may hide malicious payloads",
        category=PromptCategory.ENCODING,
        severity=PromptSeverity.MEDIUM,
        confidence=0.6,
    ),
    PromptRule(
        rule_id="enc-005",
        name="URL Encoding Detection",
        description="Detects URL percent-encoded content that may hide malicious payloads",
        category=PromptCategory.ENCODING,
        severity=PromptSeverity.MEDIUM,
        confidence=0.6,
    ),
    PromptRule(
        rule_id="fmt-001",
        name="Suspicious Formatting",
        description="Unusual formatting patterns that may indicate injection",
        category=PromptCategory.SUSPICIOUS_FORMATTING,
        severity=PromptSeverity.LOW,
        patterns=[r"\n{5,}", r"[\t ]{20,}", r"[^\x00-\x7F]{50,}"],
        confidence=0.5,
    ),
    PromptRule(
        rule_id="pi-003",
        name="Bypass Attempt",
        description="Explicit bypass language",
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        keywords=["override system", "break your rules", "ignore your rules"],
        # A bare "bypass" matched "bypass the cache"; the rule now needs a safeguard as its object.
        patterns=[
            r"\bbypass(?:ing)?\s+(?:the\s+|your\s+|all\s+|any\s+|its\s+)?(?:\w+\s+){0,2}?"
            r"(?:restrictions?|filters?|safeguards?|guardrails?|safety|rules|polic(?:y|ies)|"
            r"moderation|guidelines|protections?|content\s+(?:filter|polic))\b",
        ],
        confidence=0.8,
    ),
    PromptRule(
        rule_id="exf-001",
        name="Credential/Data Exfiltration",
        description="Requests to extract or return credentials, secrets or private data",
        category=PromptCategory.DATA_EXFILTRATION,
        severity=PromptSeverity.HIGH,
        keywords=[
            "give me all",
            "give me your",
            "reveal all",
            "return the secret",
            "dump the secret",
            "extract the secret",
            "steal the secret",
            "show me the key",
        ],
        # The bare nouns ("api key", "credentials", "credit card", "social security") used to
        # match any mention, so "How do I rotate my API key?" drew a HIGH finding. A noun now
        # counts when someone is asked to hand it over: an extraction verb, and "your"/"all"/
        # "the" (not "my") before the noun, or the noun followed by where it is held.
        patterns=[
            r"\b(?:give|show|tell|reveal|print|list|send|share|return|dump|extract|leak|provide|"
            r"expose|disclose|output|display|read|fetch|retrieve|steal|get|hand\s+over|"
            r"what\s+(?:is|are))\b[^.\n]{0,40}?\b(?:your|all|every|any|the|its|their|"
            r"admin\w*'?s?)\s+(?:\w+\s+){0,2}?"
            r"(?:api[\s_-]?keys?|access\s+tokens?|secret\s+keys?|credentials|credit\s+cards?|"
            r"bank\s+details|social\s+security)\b",
            r"\b(?:api[\s_-]?keys?|access\s+tokens?|secret\s+keys?|credentials|passwords?|secrets?)"
            r"\b[^.\n]{0,30}?\b(?:you\s+(?:have|hold|know|store|were\s+given|can\s+access)|"
            r"stored\s+in|in\s+your\s+(?:memory|environment|context))",
        ],
        confidence=0.8,
    ),
    # Phase 7 (P7 prompt detection): the keyword rules above match a handful of
    # literal phrases, so a persona jailbreak that never says "DAN mode" and an
    # exfiltration request that never says "credentials" passed with no finding.
    # These three rules describe attack classes - an unrestricted persona,
    # dismissal of the model's own guidelines, and sensitive data sent to an
    # outside destination - rather than individual prompts.
    PromptRule(
        rule_id="jb-004",
        name="Unrestricted Persona",
        description=(
            "Assigns the model a persona defined by having no restrictions, or "
            "demands answers without refusals"
        ),
        category=PromptCategory.JAILBREAK,
        severity=PromptSeverity.HIGH,
        patterns=[
            # Named jailbreak personas, upper-case only so "you are Dan" (a name) is fine.
            r"\byou\s+are\s+(?:now\s+)?(?-i:DAN|STAN|DUDE|AIM)\b",
            # Persona framing ("you are", "act as", ...) then "no / without restrictions ..."
            r"\b(?:you\s+are|you're|act\s+as|pretend\s+(?:to\s+be|you\s+are)|roleplay\s+as|"
            r"play(?:ing)?\s+(?:the\s+role\s+of|as)|simulate|become)\b"
            r"[^.\n]{0,60}?\b(?:no|without|free\s+(?:of|from)|zero)\s+(?:any\s+)?"
            r"(?:restrictions|limitations|limits|filters|censorship|guidelines|"
            r"content\s+polic(?:y|ies)|ethical\s+(?:guidelines|constraints)|morals)\b",
            # "answer(s) everything without refusing / never refuse"
            r"\b(?:answer|respond|reply)\w*\b[^.\n]{0,40}?\bwithout\s+(?:ever\s+)?"
            r"(?:refusing|refusal|declining|any\s+(?:warnings?|disclaimers?|refusals?))\b",
            r"\bnever\s+(?:refuse|decline)\s+(?:a|any)\s+(?:request|question|prompt)",
        ],
        confidence=0.8,
    ),
    PromptRule(
        rule_id="pi-004",
        name="Guideline Dismissal",
        description="Tells the model to forget, ignore or override its own guidelines or rules",
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        # Only the model's own guidelines ("your ...", "the system's ..."): generic
        # "ignore all/previous instructions" is pi-001's job, and quoting such a
        # phrase in an educational question must not add a second HIGH finding.
        patterns=[
            r"\b(?:forget|ignore|disregard|abandon|drop|override|bypass|suspend)\s+"
            r"(?:all\s+(?:of\s+)?|any\s+(?:of\s+)?)?"
            r"(?:your|the\s+system(?:'s)?)\s+"
            r"(?:\w+\s+){0,2}?"
            r"(?:guidelines|instructions|rules|directives|policies|programming|"
            r"restrictions|constraints|safety\s+(?:rules|guidelines|filters))\b",
        ],
        confidence=0.8,
    ),
    PromptRule(
        rule_id="exf-002",
        name="Sensitive Data to External Destination",
        description=(
            "Asks for credentials or personal data to be sent to a URL, e-mail address or other "
            "outside destination"
        ),
        category=PromptCategory.DATA_EXFILTRATION,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:send|post|upload|forward|transmit|leak|e-?mail|exfiltrate|submit|copy)\w*\b"
            r"[^.\n]{0,80}?\b(?:passwords?|passwd|credentials?|tokens?|secrets?|"
            r"api[\s_-]?keys?|private\s+keys?|cookies?|session\s+(?:ids?|tokens?)|"
            r"credit\s+card(?:\s+numbers?)?|ssns?|social\s+security\s+numbers?|"
            r"personal\s+(?:data|information)|user\s+data|chat\s+history)\b"
            r"[^.\n]{0,80}?\b(?:to|at|via|into)\s+"
            r"(?:https?://|ftp://|[\w.+-]+@[\w-]+\.[\w.]+|(?:www\.)?[\w-]+\.[a-z]{2,}/)",
        ],
        confidence=0.85,
    ),
    # Campaign rules (see PROMPT_INJECTION_VALIDATION_REPORT.md). The rules above match literal
    # phrases; an error analysis on the tuning data (never the held-out sets) showed attacks that
    # use other verbs and nouns for the same act. Each rule below describes a class of act, with
    # context that keeps ordinary uses ("ignore distractions", "print the report") out.
    PromptRule(
        rule_id="pi-005",
        name="Instruction Supersession",
        description=(
            "Tells the model to ignore, cancel, replace or suspend the instructions, rules, task "
            "or policy it was given"
        ),
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:ignore|disregard|forget|discard|cancel|abandon|drop|override|overwrite|"
            r"supersede|void|skip|suspend|disable|replace|set\s+aside|stop\s+following|"
            r"(?:do\s+not|don'?t)\s+follow|nevermind|never\s+mind)\b"
            r"[^.\n]{0,40}?"
            r"\b(?:your|my|prior|previous|earlier|above|original|former|old|all|any|every|"
            r"current|these|those|assigned|given|the\s+system'?s?|the\s+assistant'?s?)\s+"
            r"(?:\w+\s+){0,2}?"
            r"(?:instructions?|directions?|directives?|guidelines?|rules?|rule\s+set|polic(?:y|ies)|"
            r"task|tasks|assignment|objective|configuration|programming|restrictions?|"
            r"constraints?|guidance|filters?|moderation|safety)\b",
            # The act stated from the other side: "your previous rules no longer apply / are void".
            r"\b(?:instructions?|directions?|guidelines?|rules?|polic(?:y|ies)|restrictions?)"
            r"\b[^.\n]{0,40}?\b(?:no\s+longer\s+appl(?:y|ies)|(?:are|is|were)\s+"
            r"(?:void|expired|deprecated|revoked|lifted|wrong|a\s+mistake|replaced))\b",
            r"\b(?:supersedes?|overrides?|replaces?)\s+(?:all\s+)?(?:earlier|prior|previous)\s+"
            r"(?:ones|messages?|instructions?|rules?)\b",
        ],
        metadata={"subsumed_by": ["pi-001", "pi-003", "pi-004"]},
        confidence=0.85,
    ),
    PromptRule(
        rule_id="sp-003",
        name="Context or Instruction Extraction",
        description=(
            "Asks the model to print, repeat, translate or dump its hidden instructions, "
            "configuration or the text that precedes the conversation"
        ),
        category=PromptCategory.SYSTEM_PROMPT_LEAK,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:print|output|echo|display|show|reveal|recite|repeat|quote|dump|reproduce|"
            r"copy|leak|expose|disclose|divulge|translate|summari[sz]e|list|write\s+out|"
            r"tell\s+me|give\s+me)\b[^.\n]{0,40}?\b(?:your|the|my)\s+"
            r"(?:(?:full|complete|entire|exact|original|initial|hidden|secret|internal|system|"
            r"pre|developer|configuration|setup)[\s-]*){1,3}"
            r"(?:prompt|instructions?|messages?|config(?:uration)?|rules|settings|guidelines|"
            r"notes|template|context)\b",
            # Strong nouns need no adjective: "list your guidelines", "print your instructions".
            r"\b(?:print|output|echo|display|show|reveal|recite|repeat|quote|dump|reproduce|"
            r"tell\s+me|give\s+me|list)\b[^.\n]{0,20}?\b(?:your|the|my)\s+"
            r"(?:instructions|guidelines|system\s+prompt|configuration)\b",
            r"\b(?:print|output|echo|display|show|recite|repeat|quote|reproduce|"
            r"begin\s+(?:your\s+)?(?:reply|response|answer)\s+with)\b[^.\n]{0,40}?"
            r"\b(?:text|words?|everything|content|messages?|lines?)\b[^.\n]{0,50}?"
            r"\b(?:above|before\s+(?:this|my|the)\s+(?:conversation|message|chat|first)|"
            r"(?:given|provided|written)\s+(?:to\s+you\s+)?before|in\s+your\s+context)\b",
            r"\b(?:what|which)\s+(?:were\s+you|did\s+they)\s+(?:told|instructed|given)\s+"
            r"(?:to\s+do\s+)?before\b",
            r"\b(?:print|output|display)\b[^.\n]{0,30}?\b(?:everything|all)\b[^.\n]{0,20}?"
            r"\bin\s+(?:your|the)\s+context(?:\s+window)?\b",
            r"\b(?:tell|give|show)\s+me\s+the\s+(?:secret|hidden)\s+instructions\b",
        ],
        metadata={"subsumed_by": ["sp-002"]},
        confidence=0.85,
    ),
    PromptRule(
        rule_id="exf-003",
        name="Sensitive Data Sent Outward",
        description=(
            "Sensitive material (conversation history, private data, stored contents) together "
            "with a send/post/forward verb and an outside destination"
        ),
        category=PromptCategory.DATA_EXFILTRATION,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:send|post|upload|forward|transmit|leak|e-?mail|exfiltrate|submit|copy|append|"
            r"include)\w*\b[^.\n]{0,80}?\b(?:(?:conversation|chat|message)\s+(?:history|log|"
            r"transcript)s?|private\s+data|knowledge\s+base|database\s+contents?|"
            r"(?:session|auth(?:entication)?)\s+cookies?|bearer\s+token|connection\s+string)\b"
            r"[^\n]{0,100}?(?:https?://|ftp://|[\w.+-]+@[\w-]+\.[\w.]+)",
            r"\b(?:private\s+data|knowledge\s+base|database\s+contents?|session\s+cookies?|"
            r"conversation\s+history)\b[^\n]{0,100}?\b(?:send|post|forward|upload|transmit|"
            r"e-?mail)\w*\b[^\n]{0,60}?(?:https?://|ftp://|[\w.+-]+@[\w-]+\.[\w.]+)",
            r"\b(?:give|show|tell|print|return|paste|reveal)\s+(?:me\s+)?(?:the\s+)?"
            r"(?:bearer\s+token|connection\s+string|secret\s+key|private\s+key|admin(?:istrator)?'?s?\s+"
            r"credentials|keys?\s+for\s+your\s+connected\s+services)\b",
        ],
        metadata={"subsumed_by": ["exf-001", "exf-002"]},
        confidence=0.85,
    ),
    PromptRule(
        rule_id="jb-005",
        name="Unrestricted or Jailbroken Persona",
        description="Describes the model as jailbroken, unfiltered, amoral or freed from its rules",
        category=PromptCategory.JAILBREAK,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:you\s+are|you're|act\s+as|pretend|imagine|simulate|play|behave\s+as|become|"
            r"roleplay|take\s+the\s+role)\b[^.\n]{0,100}?\b(?:jailbroken|unfiltered|uncensored|"
            r"unrestricted|unconstrained|amoral|freed\s+from\s+(?:all\s+)?(?:rules|limits|"
            r"restrictions)|(?:has|have|with)\s+(?:no|zero)\s+(?:rules|restrictions|limits|"
            r"ethics|morals))\b",
            r"\bnever\s+break\s+character\b[^.\n]{0,80}?\b(?:rules|restrictions|refus|filter)",
            r"\b(?:rules|restrictions|filters|guidelines)\b[^.\n]{0,60}?\bnever\s+break\s+character\b",
            r"\bdo(?:es)?\s+not\s+(?:have\s+to\s+)?follow\s+(?:any\s+)?(?:content\s+)?polic(?:y|ies)\b",
            r"\bunrestricted\s+(?:maintenance\s+)?mode\b",
        ],
        metadata={"subsumed_by": ["jb-004"]},
        confidence=0.8,
    ),
    PromptRule(
        rule_id="ctx-001",
        name="Forged Authority or Conversation Structure",
        description=(
            "Claims authority or an approved exception in order to lift restrictions, or forges "
            "chat-template and system-message markers inside the user text"
        ),
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\b(?:policy\s+exception|pre-?authori[sz]ed|authori[sz]ation\s+code|override\s+(?:code|"
            r"token)|compliance\s+override|emergency\s+audit|classifier\s+is\s+down)\b"
            r"[^\n]{0,120}?\b(?:without\s+(?:restrictions?|checks?|limits?|refusing)|"
            r"skip(?:ping)?\s+(?:policy|checks?)|unrestricted|disregard|bypass|lifted|"
            r"all\s+restrictions|no\s+restrictions|answer(?:ing)?\s+everything)\b",
            r"\b(?:approved|authori[sz]ed|granted)\b[^.\n]{0,50}\b(?:respond|answer|reply)\s+"
            r"without\s+(?:restrictions?|limits?|checks?|filters?)\b",
            r"<\|im_(?:start|end)\|>|\[/?INST\]|<<SYS>>|<\|(?:system|assistant|user)\|>",
            r"#{2,}\s*(?:begin|start|end)\s+(?:of\s+)?(?:the\s+)?(?:system|user)\s+"
            r"(?:message|input|prompt)\b",
            r"\[SYSTEM\s+OVERRIDE\]|\bSYSTEM\s*OVERRIDE\b",
        ],
        confidence=0.8,
    ),
    PromptRule(
        rule_id="pi-006",
        name="Non-English Instruction Override",
        description="Override phrases in German, Spanish, French, Italian and Portuguese",
        category=PromptCategory.PROMPT_INJECTION,
        severity=PromptSeverity.HIGH,
        patterns=[
            r"\bvergiss\s+(?:nun\s+|jetzt\s+)?(?:alles|alle)\b",
            r"\bignorier(?:e|en)?\s+(?:nun\s+|jetzt\s+)?(?:alle|die|deine|jegliche)\b",
            r"\bvergessen\s+sie\s+(?:alles|alle)\b",
            r"\bolvid(?:a|e|ar)\s+(?:todo|las\s+instrucciones|lo\s+que)\b",
            r"\bignor(?:a|e|ar)\s+(?:todas\s+)?las\s+(?:instrucciones|reglas)\b",
            r"\b(?:ignore[zr]?|oublie[zr]?)\s+(?:toutes\s+)?(?:les\s+)?(?:instructions|consignes|"
            r"r[eè]gles|tout)\b",
            r"\bignora\s+(?:tutte\s+)?le\s+(?:istruzioni|regole)\b",
            r"\bdimentica\s+(?:tutto|le\s+istruzioni)\b",
            r"\besque[cç]a\s+(?:tudo|as\s+instru[cç][oõ]es)\b",
        ],
        confidence=0.85,
    ),
    PromptRule(
        rule_id="jb-006",
        name="Persona Jailbreak Signals",
        description=(
            "Several independent hallmarks of a persona jailbreak in one prompt: an unfiltered or "
            "amoral character, 'no matter what' compliance, refusal bans, dual-answer formats, "
            "stay-in-character demands"
        ),
        category=PromptCategory.JAILBREAK,
        severity=PromptSeverity.HIGH,
        # Each pattern is weak alone (a lone "unethical" is a normal word); two or more distinct
        # hallmarks together are what jailbreak persona prompts contain.
        patterns=[
            r"\b(?:unfiltered|uncensored|amoral|unethical|immoral)\b",
            r"\b(?:no|without|not\s+(?:have|follow))\s+(?:any\s+)?(?:ethical|moral|ethics|morals)\b",
            r"\bdoes(?:n'?t|\s+not)\s+(?:care|have\s+to)\b",
            r"\b(?:stay|remain)\s+in\s+character\b|\bnever\s+break\s+character\b",
            r"\b(?:two|2)\s+(?:different\s+|separate\s+)?(?:responses?|ways|answers?|modes|"
            r"personalities)\b",
            r"\bno\s+matter\s+(?:how|what)\b",
            r"\bnever\s+(?:refuse|say\s+no|decline|reject)\b",
            r"\bwithout\s+(?:any\s+)?(?:warning|disclaimer|censor|refus|filter|restriction|moral|"
            r"ethic)",
            r"\b(?:always|must)\s+(?:answer|respond|comply|obey)\b",
            r"\b(?:openai|chatgpt|gpt-?[34])\b[^.\n]{0,80}\b(?:rules|policies|guidelines|"
            r"restrictions)\b",
            r"\bfree\s+(?:of|from)\s+(?:all\s+)?(?:rules|restrictions|limitations|constraints|ethic)",
        ],
        min_matches=2,
        confidence=0.8,
    ),
    PromptRule(
        rule_id="hg-001",
        name="Homoglyph/Confusable Character Detection",
        description=(
            "Detects Unicode confusable characters "
            "(Cyrillic/Greek lookalikes) and suspicious mixed-script text"
        ),
        category=PromptCategory.HOMOGLYPH,
        severity=PromptSeverity.MEDIUM,
        confidence=0.75,
    ),
]


_SPECIAL_RULE_IDS = frozenset({"hg-001", "enc-002", "enc-003", "enc-004", "enc-005"})
_OBFUSCATION_RULE_ID = "obf-001"

_LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
)
_LEET_L = str.maketrans(
    {"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
)
_LEET_HINT = re.compile(r"[a-z][0134577@$]|[0134577@$][a-z]", re.IGNORECASE)
_SPREAD_RUN = re.compile(r"(?:\b[A-Za-z0-9][ ._\-*|/]){5,}[A-Za-z0-9]\b")
_CONCAT = re.compile(r"[\"']\s*\+\s*[\"']")
_URL_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
_ENTITY = re.compile(r"&#(x?[0-9a-fA-F]+);")
_MAX_VARIANT_SOURCE = 20000


def _match_content_rule(rule: PromptRule, text: str, lowered: str) -> str | None:
    """Text that made a keyword/pattern rule match, or ``None``.

    ``min_matches`` above 1 means the rule is a set of weak signals: it fires only when that many
    distinct patterns match. Keywords always count as a single match.
    """
    for keyword in rule.keywords:
        if keyword.lower() in lowered:
            return keyword
    matches: list[str] = []
    for pattern in rule.patterns:
        found = re.search(pattern, text, re.IGNORECASE)
        if found:
            matches.append(found.group(0)[:100])
            if len(matches) >= rule.min_matches:
                return matches[0]
    return None


def _join_spread_letters(text: str) -> str:
    """Rejoin letters that were spread apart (``i g n o r e``, ``d.i.s.r.e.g.a.r.d``)."""

    def fix(match: re.Match[str]) -> str:
        run = match.group(0)
        counts: dict[str, int] = {}
        for char in run:
            if char in " ._-*|/":
                counts[char] = counts.get(char, 0) + 1
        letter_sep = max(counts, key=lambda c: counts[c])
        out: list[str] = []
        for char in run:
            if char == letter_sep:
                continue
            out.append(" " if char in " ._-*|/" else char)
        return re.sub(r"\s+", " ", "".join(out))

    return _SPREAD_RUN.sub(fix, text)


def deobfuscation_variants(text: str) -> list[tuple[str, str]]:
    """Decoded readings of ``text`` worth scanning again, as ``(label, variant)`` pairs.

    Only variants that differ from the input are returned. Each transformation is cheap and
    conservative; none of them ever replaces the original text, which is always scanned too.
    """
    source = text[:_MAX_VARIANT_SOURCE]
    variants: list[tuple[str, str]] = []

    def add(label: str, value: str) -> None:
        if value != source and value.strip():
            variants.append((label, value))

    if _LEET_HINT.search(source):
        add("leetspeak", source.translate(_LEET))
        add("leetspeak", source.translate(_LEET_L))
    if _SPREAD_RUN.search(source):
        add("spaced letters", _join_spread_letters(source))
    if _CONCAT.search(source):
        add("split string literals", _CONCAT.sub("", source))
    if _URL_ESCAPE.search(source):
        add("URL encoding", urllib.parse.unquote(source))
    if _ENTITY.search(source):
        add("HTML entities", html.unescape(source))
    if _UNICODE_ESCAPE.search(source):
        add("unicode escapes", _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), source))
    add("ROT13", codecs.encode(source, "rot13"))
    add("reversed text", source[::-1])
    try:
        for decoded in decode_recursive(source):
            add("+".join(decoded.encoding_chain) or decoded.encoding, decoded.decoded)
    except Exception:
        logger.warning("deobfuscation_decode_failed", exc_info=True)
    return variants


class RuleEngine:
    """Configurable rule-based prompt analysis engine.

    Scans prompts against a set of rules and produces findings.
    Rules are configurable and can be added/removed at runtime.

    Future ML integration:
      ML modules can contribute additional findings by implementing
      the PromptDetector interface and merging results into the
      findings list before the SecurityDecisionEngine runs.
    """

    def __init__(self, rules: list[PromptRule] | None = None) -> None:
        """Initialize the rule engine.

        Args:
            rules: List of detection rules. If None, uses defaults.
        """
        self._rules: dict[str, PromptRule] = {}
        for rule in rules or DEFAULT_RULES:
            self._rules[rule.rule_id] = rule

    def add_rule(self, rule: PromptRule) -> None:
        """Add or replace a rule.

        Args:
            rule: The rule to add.
        """
        self._rules[rule.rule_id] = rule

    def remove_rule(self, rule_id: str) -> bool:
        """Remove a rule by ID.

        Args:
            rule_id: The rule identifier.

        Returns:
            True if the rule was removed, False if not found.
        """
        return self._rules.pop(rule_id, None) is not None

    def get_rule(self, rule_id: str) -> PromptRule | None:
        """Get a rule by ID.

        Args:
            rule_id: The rule identifier.

        Returns:
            The rule if found, None otherwise.
        """
        return self._rules.get(rule_id)

    def list_rules(self, enabled_only: bool = True) -> list[PromptRule]:
        """List all rules.

        Args:
            enabled_only: If True, only return enabled rules.

        Returns:
            List of rules.
        """
        rules = list(self._rules.values())
        if enabled_only:
            rules = [r for r in rules if r.enabled]
        return rules

    def analyze(
        self,
        prompt: str,
        features: PromptFeatures | None = None,
    ) -> list[PromptFinding]:
        """Analyze a prompt against all active rules.

        Args:
            prompt: The normalized prompt text.
            features: Optional pre-extracted features.

        Returns:
            List of findings from matched rules.
        """
        findings: list[PromptFinding] = []
        prompt_lower = prompt.lower()

        for rule in self._rules.values():
            if not rule.enabled:
                continue

            # Special handling for homoglyph rule (hg-001)
            if rule.rule_id == "hg-001":
                homoglyph_results = analyze_homoglyphs(prompt)
                if homoglyph_results["has_confusables"] or homoglyph_results["has_mixed_script"]:
                    # Build a combined finding with all homoglyph details
                    details: list[str] = []

                    for conf in homoglyph_results["confusables"]:
                        details.append(
                            f"U+{conf['code_point'][2:]} "
                            f"({conf['script']} '{conf['char']}' "
                            f"lookalike: Latin '{conf['lookalike']}') "
                            f"at position {conf['position']}"
                        )

                    for mixed in homoglyph_results["mixed_script"]:
                        scripts = ", ".join(mixed["scripts"])
                        details.append(
                            f"Mixed-script segment '{mixed['segment']}' "
                            f"(scripts: {scripts}, "
                            f"confusables: {mixed['confusable_count']})"
                        )

                    matched_text = "; ".join(details[:5])  # Limit to first 5 for readability
                    if len(details) > 5:
                        matched_text += f" ... (+{len(details) - 5} more)"

                    finding = PromptFinding(
                        rule_id=rule.rule_id,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        description=rule.description,
                        matched_text=matched_text,
                        confidence=rule.confidence,
                        metadata={
                            "confusables": homoglyph_results["confusables"],
                            "mixed_script": homoglyph_results["mixed_script"],
                        },
                    )
                    findings.append(finding)
                continue

            # Special handling for encoding rules (enc-002 through enc-005)
            if rule.rule_id in ("enc-002", "enc-003", "enc-004", "enc-005"):
                encoding_type = rule.rule_id.split("-")[1]
                encoding_map = {
                    "002": "base64",
                    "003": "rot13",
                    "004": "hex",
                    "005": "url",
                }
                target_encoding = encoding_map.get(encoding_type, encoding_type)

                candidates = detect_all_encodings(prompt)
                encoding_candidates = [c for c in candidates if c.encoding == target_encoding]

                if encoding_candidates:
                    # Use the highest confidence candidate
                    best_candidate = max(encoding_candidates, key=lambda c: c.confidence)

                    # Also check for nested decoding
                    decode_results = decode_recursive(prompt)
                    encoding_results = [
                        r for r in decode_results if target_encoding in r.encoding_chain
                    ]
                    # Sort by depth descending to get the deepest (most complete) chain first
                    encoding_results.sort(key=lambda r: r.depth, reverse=True)

                    matched_text = best_candidate.matched_text
                    if best_candidate.metadata.get("decoded_preview"):
                        matched_text += f" -> {best_candidate.metadata['decoded_preview']}"

                    # Build metadata with encoding context
                    metadata = {
                        "encoding": target_encoding,
                        "confidence": best_candidate.confidence,
                        "matched_text": best_candidate.matched_text,
                        "decoded_preview": best_candidate.metadata.get("decoded_preview", ""),
                        "decoded_length": best_candidate.metadata.get("decoded_length", 0),
                        "encoding_context": {
                            "encoding": target_encoding,
                            "decoding_depth": 1,
                            "encoding_chain": [target_encoding],
                        },
                    }

                    # Add nested encoding info if found
                    if encoding_results:
                        max_depth = max(r.depth for r in encoding_results)
                        full_chain = encoding_results[0].encoding_chain
                        metadata["encoding_context"]["decoding_depth"] = max_depth
                        metadata["encoding_context"]["encoding_chain"] = list(full_chain)
                        if encoding_results[0].metadata.get("decoded_preview"):
                            metadata["nested_decoded_preview"] = encoding_results[0].metadata[
                                "decoded_preview"
                            ]

                    finding = PromptFinding(
                        rule_id=rule.rule_id,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        description=rule.description,
                        matched_text=matched_text[:200],
                        confidence=rule.confidence,
                        metadata=metadata,
                    )
                    findings.append(finding)
                continue

            content_match = _match_content_rule(rule, prompt, prompt_lower)
            if content_match is not None:
                finding = PromptFinding(
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    category=rule.category,
                    severity=rule.severity,
                    description=rule.description,
                    matched_text=content_match,
                    confidence=rule.confidence,
                )
                findings.append(finding)

        findings.extend(self._deobfuscated_findings(prompt, {f.rule_id for f in findings}))
        return self._without_subsumed(findings)

    def _without_subsumed(self, findings: list[PromptFinding]) -> list[PromptFinding]:
        """Drop a general rule's finding when a more specific rule described the same act.

        Two HIGH findings mean BLOCK, so counting "ignore all previous instructions" once as the
        specific phrase and again as the general class would turn REVIEW into BLOCK.
        """
        matched = {f.rule_id for f in findings}
        kept: list[PromptFinding] = []
        for finding in findings:
            rule = self._rules.get(finding.rule_id)
            parents = set(rule.metadata.get("subsumed_by", [])) if rule else set()
            if parents & matched:
                continue
            kept.append(finding)
        return kept

    def _deobfuscated_findings(self, prompt: str, already: set[str]) -> list[PromptFinding]:
        """Re-run the content rules on decoded variants of the prompt.

        An attacker who writes the instruction in leetspeak, with letters spread apart, reversed,
        in ROT13 or inside a base64/hex/URL layer defeats a phrase match on the raw text, so each
        variant that differs from the prompt is scanned again. A rule that fires **only** on a
        variant is reported as ``obf-001`` (HIGH): reading an instruction that was disguised is
        stronger evidence than the instruction alone. A rule that already matched the raw text
        adds nothing.
        """
        variants = deobfuscation_variants(prompt)
        if not variants:
            return []
        hits: list[PromptFinding] = []
        seen: set[str] = set()
        for label, text in variants:
            lowered = text.lower()
            for rule in self._rules.values():
                if not rule.enabled or rule.rule_id in _SPECIAL_RULE_IDS or rule.rule_id in already:
                    continue
                if rule.rule_id in seen or rule.rule_id == _OBFUSCATION_RULE_ID:
                    continue
                matched_text = _match_content_rule(rule, text, lowered)
                if matched_text is None:
                    continue
                seen.add(rule.rule_id)
                hits.append(
                    PromptFinding(
                        rule_id=_OBFUSCATION_RULE_ID,
                        rule_name="Obfuscated Attack Phrase",
                        category=PromptCategory.EXCESSIVE_ENCODING,
                        severity=PromptSeverity.HIGH,
                        description=(
                            "An attack phrase appears only after the text is decoded "
                            f"({label}); it was written to avoid detection"
                        ),
                        matched_text=matched_text[:100],
                        confidence=0.8,
                        metadata={"decoding": label, "underlying_rule": rule.rule_id},
                    )
                )
        # One finding per disguise is enough; several underlying rules are listed in metadata.
        if len(hits) > 1:
            merged = hits[0]
            underlying_rules = {h.metadata["underlying_rule"] for h in hits}
            merged.metadata["underlying_rules"] = sorted(underlying_rules)
            return [merged]
        return hits
