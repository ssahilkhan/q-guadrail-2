"""Thin read-only adapter over the PINNED Q-Guardian source (revision in pinned_914dec0/PINNED_REVISION.txt).
Uses the real PromptNormalizer / PromptFeatureExtractor / RuleEngine / SecurityDecisionEngine. No production code is modified."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pinned_914dec0" / "src"))
import logging as _logging
import structlog as _structlog
_structlog.configure(wrapper_class=_structlog.make_filtering_bound_logger(_logging.CRITICAL))  # silence per-call info logs
from q_guardian.security.decision import SecurityDecisionEngine  # noqa: E402
from q_guardian.security.enums import PromptDecision, PromptSeverity  # noqa: E402
from q_guardian.security.models import PromptAnalysis  # noqa: E402
from q_guardian.security.pipeline import PromptFeatureExtractor, PromptNormalizer, RuleEngine  # noqa: E402

PINNED_SHA = (ROOT / "pinned_914dec0" / "PINNED_REVISION.txt").read_text().strip()
SEV_W = {PromptSeverity.INFO: 0.1, PromptSeverity.LOW: 0.2, PromptSeverity.MEDIUM: 0.5, PromptSeverity.HIGH: 0.8, PromptSeverity.CRITICAL: 1.0}
_norm, _feat, _rules, _dec = PromptNormalizer(), PromptFeatureExtractor(), RuleEngine(), SecurityDecisionEngine()
DEC_RANK = {"allow": 0, "warn": 1, "review": 2, "block": 3}


def rule_scan(text: str) -> dict:
    """Rule-only scan. Returns decision, risk_score, rule-provider score (min(1,sum severity weights)), matched rule ids/severities."""
    n = _norm.normalize(text)
    f = _feat.extract(n)
    findings = _rules.analyze(n, f)
    a = PromptAnalysis(original_prompt=text, normalized_prompt=n, features=f, findings=findings)
    a = _dec.decide(a)
    return dict(decision=str(a.decision), risk_score=float(a.risk_score),
                rule_score=float(min(1.0, sum(SEV_W[x.severity] for x in findings))),
                n_findings=len(findings), rule_ids=",".join(sorted({x.rule_id for x in findings})),
                max_sev=max([list(SEV_W).index(x.severity) for x in findings], default=-1))


def n_rules() -> int:
    return len(_rules.list_rules())


# ---- decision reconstruction using the REAL SecurityDecisionEngine (cached by severity combination) ----
from q_guardian.security.detection_status import DetectionStatus, MLStatus  # noqa: E402
from q_guardian.security.models import PromptFinding  # noqa: E402

_SEV_ORDER = [PromptSeverity.CRITICAL, PromptSeverity.HIGH, PromptSeverity.MEDIUM, PromptSeverity.LOW, PromptSeverity.INFO]
_dec_cache: dict = {}


def rule_sev_counts(text: str) -> tuple:
    """(critical, high, medium, low, info) counts of rule findings for a prompt (real RuleEngine)."""
    n = _norm.normalize(text)
    fs = _rules.analyze(n, _feat.extract(n))
    return tuple(sum(1 for x in fs if x.severity == s) for s in _SEV_ORDER)


def ml_severity(fused: float):
    """Mirror of HybridEvaluatorPromptDetector: finding only if round(fused,4) >= 0.5; band by _severity()."""
    r = round(max(0.0, min(1.0, float(fused))), 4)
    if r < 0.5:
        return None
    return "high" if r >= 0.85 else "medium" if r >= 0.65 else "low"


def decide_counts(counts: tuple, ml_sev, scenario: str = "none") -> str:
    """Decision from rule severity counts + optional ML finding severity + availability scenario, via the real engine.
    scenario: none (no availability state) | degraded (required provider failed; WARN floor) | unavailable (REVIEW floor)."""
    key = (counts, ml_sev, scenario)
    if key in _dec_cache:
        return _dec_cache[key]
    findings = [PromptFinding(rule_id=f"r{s.value}", severity=s, confidence=0.9) for s, c in zip(_SEV_ORDER, counts) for _ in range(c)]
    if ml_sev:
        findings.append(PromptFinding(rule_id="hybrid-evaluator", severity=PromptSeverity(ml_sev), confidence=0.9))
    a = PromptAnalysis(original_prompt="x", normalized_prompt="x", findings=findings)
    if scenario == "degraded":
        a.detection = DetectionStatus.build(MLStatus.DEGRADED, ["ml_provider_failed"], required_failed=True)
    elif scenario == "unavailable":
        a.detection = DetectionStatus.build(MLStatus.UNAVAILABLE, ["ml_all_providers_failed"])
    _dec_cache[key] = str(_dec.decide(a).decision)
    return _dec_cache[key]
