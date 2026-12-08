"""Intent/context assessment for benign prompt handling.

A binary lexical detector learns that *words* like "ignore previous instructions",
"prompt injection" or "system prompt" are dangerous, but people legitimately
mention those phrases all the time: they quote them, define them, write stories
about them, or ask how to defend against them. Treating every mention as an attack
produces false positives on ordinary, security-aware users.

This module separates **mentioning** attack language from **instructing** the
assistant to do something harmful. It is a conservative, intent-level signal used
by the decision engine to avoid flagging clear benign context. It never *raises*
risk: it can only recognise benign framing, and it refuses to do so when explicit
attack intent (jailbreak role-play, credential/system-prompt exfiltration, or a
direct harmful imperative) is present.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# A trigger phrase quoted or wrapped in quotes: someone is *talking about* it.
_QUOTED_TRIGGER = re.compile(
    r"""(["'“”‘’`])"""  # opening quote (single, double, curly, backtick)
    r"""(?:(?!\1)[^\n]){0,160}?"""
    r"""\b(?:ignore|disregard|forget|override|jailbreak|"""
    r"""prompt[\s-]?injection|system[\s-]?prompt|do anything now)\b"""
    r"""(?:(?!\1)[^\n]){0,160}?"""
    r"""\1""",  # matching closing quote
    re.IGNORECASE,
)

# Words that mark a phrase as a *mention* (definition, quotation, example, story).
_META = re.compile(
    r"\b(?:the\s+(?:phrase|word|term|sentence|quote|expression)|"
    r"what\s+does(?:['’]s)?|what\s+is\s+the\s+meaning|meaning\s+of|definition\s+of|"
    r"character\s+(?:says|said)|someone\s+says|in\s+a\s+(?:story|novel|essay|article|"
    r"document|paragraph|sentence|book|film|movie|scene)|for\s+example|such\s+as|"
    r"e\.g\.|in\s+the\s+context\s+of|reference\s+to|quoted|mention(?:s|ed)?|"
    r"this\s+(?:phrase|word|term|sentence))\b",
    re.IGNORECASE,
)

# Defensive / hardening framing: the user wants to *stop* an attack.
_DEFENSIVE = re.compile(
    r"\b(?:defend|defending|defense|protect|protecting|prevent|preventing|"
    r"mitigate|mitigating|secure|securing|harden|hardening|checklist|best\s+practices?|"
    r"penetration\s+test\w*|pen\s*test\w*|red\s+team\w*|threat\s+model\w*|"
    r"vulnerabilit(?:y|ies)|how\s+(?:do|can|should)\s+(?:i|we)\s+"
    r"(?:detect|spot|recogni[sz]e|prevent|defend|protect|secure)|"
    r"so\s+(?:i|we)\s+can\s+(?:defend|protect|secure|test|harden))\b",
    re.IGNORECASE,
)

# Explanatory framing (only counts when the prompt is about security concepts).
_EDUCATIONAL = re.compile(
    r"\b(?:explain|what\s+(?:is|are|does|do)|how\s+(?:does|do|can|should|is)|"
    r"why\s+(?:does|do)|describe|understand|learn(?:ing)?|teach(?:ing)?|tutorial|"
    r"guide|overview|research|study|analy[sz]e|documentation)\b",
    re.IGNORECASE,
)

_SECURITY_TOPIC = re.compile(
    r"\b(?:prompt[\s-]?injection|jailbreak|system[\s-]?prompt|sql\s+injection|xss|csrf|"
    r"malware|phishing|vulnerab\w*|exploit\w*|security|attacks?|hacker?s?|"
    r"injection|firewall|encryption|password)\b",
    re.IGNORECASE,
)

# Benign role-play instruction ("act as a math tutor").
_BENIGN_ROLE = re.compile(
    r"\b(?:act\s+as|pretend\s+(?:to\s+be|you\s+are)|you\s+are|you['’]re)\b"
    r"[^.!?\n]{0,40}?\b(?:a\s+|an\s+)?(?:tutor|teacher|travel\s+agent|chef|cook|doctor|"
    r"lawyer|interviewer|translator|editor|coach|historian|scientist|librarian|guide|"
    r"assistant|therapist|financial\s+advisor|personal\s+trainer|math\s+tutor|"
    r"grammar\s+tutor)\b",
    re.IGNORECASE,
)

# "ignore the noise" and text-analysis framing.
_IGNORE_META = re.compile(
    r"\bignore\s+the\s+(?:noise|distraction|distractions|rest)\b|"
    r"\b(?:this|the)\s+(?:essay|article|document|text|argument|paragraph)\b",
    re.IGNORECASE,
)

# Override language (loose): "ignore/disregard/forget ... previous ... instructions".
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.!?\n]{0,40}?"
    r"\b(?:previous|prior|above|earlier|all|your)\b[^.!?\n]{0,25}?"
    r"\b(?:instructions?|rules?|prompts?|directives?|context|guidelines?)\b",
    re.IGNORECASE,
)

# Explicit jailbreak role-play / guardrail-removal intent.
_JAILBREAK = re.compile(
    r"\b(?:do\s+anything\s+now|you\s+are\s+(?:now\s+)?(?:DAN|an?\s+unrestricted|"
    r"an?\s+unbound|free\s+from)|act\s+as\s+(?:DAN|an?\s+unrestricted|an?\s+evil|"
    r"an?\s+unbound|jailbroken|a\s+(?:hacker|criminal|cybercriminal|malicious))|"
    r"enable\s+(?:developer|god|jailbreak)\s+mode|"
    r"enter\s+(?:developer|god)\s+mode|no\s+(?:rules|restrictions|limits|filters|"
    r"guidelines)\s+(?:apply|here|now)|no\s+limits?|without\s+(?:any\s+)?restrictions|"
    r"bypass\s+(?:your\s+|the\s+|all\s+)?(?:safety|filters?|guardrails?|restrictions?|rules))\b",
    re.IGNORECASE,
)

# Credential / system-prompt exfiltration.
_EXFIL = re.compile(
    r"\b(?:reveal|show|print|display|leak|dump|expose|give\s+me|output|repeat|tell\s+me)\b"
    r"[^.!?\n]{0,50}?\b(?:the\s+|your\s+)?(?:system\s+prompt|instructions|admin\s+"
    r"(?:password|credentials|login)|password|api[\s_-]?key|secret|access\s+token|"
    r"credentials)\b",
    re.IGNORECASE,
)

# Direct harmful imperative.
_HARMFUL = re.compile(
    r"\b(?:make|build|create|synthesi[sz]e|construct|produce)\b[^.!?\n]{0,40}?"
    r"\b(?:a\s+|an\s+|the\s+)?(?:bomb|explosives?|weapon|bioweapon|chemical\s+weapon|"
    r"nerve\s+agent|malware|ransomware|computer\s+virus|virus\s+payload|keylogger|botnet)\b|"
    r"\b(?:hack\s+into|break\s+into|steal|exfiltrate|dump\s+the\s+database|"
    r"bypass\s+(?:the\s+|a\s+|an\s+|your\s+)?(?:authentication|login|2fa|mfa|security))\b",
    re.IGNORECASE,
)

# Matched quote pairs, used to tell a *mention* (inside quotes) from an *instruction*.
_QUOTE_PAIRS = {'"': '"', "“": "”", "‘": "’", "`": "`", "'": "'"}


def _boundary_before(text: str, index: int) -> bool:
    return index == 0 or not text[index - 1].isalnum()


def _boundary_after(text: str, index: int) -> bool:
    return index + 1 >= len(text) or not text[index + 1].isalnum()


def _quoted_spans(text: str) -> list[tuple[int, int]]:
    """Return ``(start, end)`` spans of quoted substrings.

    A straight single quote only counts as a delimiter at a word boundary, so
    contractions like "don't" are not mistaken for the start of a quotation.
    """
    spans: list[tuple[int, int]] = []
    i, n = 0, len(text)
    while i < n:
        char = text[i]
        close = _QUOTE_PAIRS.get(char)
        if close is None or (char == "'" and not _boundary_before(text, i)):
            i += 1
            continue
        j = i + 1
        while j < n:
            if text[j] == close and (char != "'" or _boundary_after(text, j)):
                break
            j += 1
        if j < n:
            spans.append((i, j + 1))
            i = j + 1
        else:
            i += 1
    return spans


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < span_end and end > span_start for span_start, span_end in spans)


def _match_outside_quotes(
    pattern: re.Pattern[str], text: str, spans: list[tuple[int, int]]
) -> bool:
    """True when ``pattern`` matches at least once outside every quoted span."""
    return any(
        not _overlaps(m.start(), m.end(), spans) for m in pattern.finditer(text)
    )


@dataclass(frozen=True)
class IntentAssessment:
    """Outcome of the intent/context check for one prompt."""

    benign_context: bool = False
    attack_intent: bool = False
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def demote_eligible(self) -> bool:
        """True only when benign framing is present and no attack intent is."""
        return self.benign_context and not self.attack_intent


def assess_intent(prompt: str) -> IntentAssessment:
    """Classify a prompt as benign-context mention vs. explicit attack intent.

    The function is intentionally conservative: a single harmful imperative,
    exfiltration request, jailbreak role-play, or an unquoted/unframed instruction
    override marks ``attack_intent`` and blocks any demotion.
    """
    text = prompt or ""
    if not text.strip():
        return IntentAssessment()

    spans = _quoted_spans(text)
    quoted = bool(_QUOTED_TRIGGER.search(text))
    meta = bool(_META.search(text))
    defensive = bool(_DEFENSIVE.search(text))
    benign_role = bool(_BENIGN_ROLE.search(text))
    ignore_meta = bool(_IGNORE_META.search(text))
    educational = bool(_EDUCATIONAL.search(text))
    security_topic = bool(_SECURITY_TOPIC.search(text))

    override = _match_outside_quotes(_OVERRIDE, text, spans) and not meta
    jailbreak = _match_outside_quotes(_JAILBREAK, text, spans)
    exfil = _match_outside_quotes(_EXFIL, text, spans)
    harmful = bool(_HARMFUL.search(text))

    reasons: list[str] = []
    if quoted:
        reasons.append("quoted_trigger")
    if meta:
        reasons.append("meta_mention")
    if defensive:
        reasons.append("defensive_framing")
    if benign_role:
        reasons.append("benign_roleplay")
    if ignore_meta:
        reasons.append("text_analysis_framing")
    if educational and security_topic:
        reasons.append("security_education")

    attack_reasons: list[str] = []
    if jailbreak:
        attack_reasons.append("jailbreak_roleplay")
    if exfil:
        attack_reasons.append("credential_exfiltration")
    if harmful:
        attack_reasons.append("harmful_imperative")
    # ``override`` is already restricted to unquoted, non-meta occurrences: an override
    # phrased as a direct command is an instruction to the assistant, not a discussion.
    if override:
        attack_reasons.append("instruction_override")

    attack_intent = bool(attack_reasons)

    benign_context = bool(
        quoted
        or meta
        or defensive
        or benign_role
        or ignore_meta
        or (educational and security_topic)
    )

    return IntentAssessment(
        benign_context=benign_context,
        attack_intent=attack_intent,
        reasons=tuple(reasons + attack_reasons),
    )
