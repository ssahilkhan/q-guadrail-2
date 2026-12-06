"""Compute detection metrics from ``run_campaign`` output.

Operating points (what counts as "flagged"):

* ``any_flag``       decision is warn, review or block (the baseline convention of
                     ``scripts.qa.security_report``: anything but allow);
* ``review_block``   decision is review or block;
* ``block_only``     decision is block;
* ``rules_only``     the decision the rule findings alone would have produced (ML finding removed);
* ``ml_only``        the fused ML model score reached its threshold.

``rules_only`` replays the decision cascade of ``SecurityDecisionEngine`` on the stored findings and
is checked against the live decision in ``verify_rules_only_replay``. Every rate comes with a 95%
Wilson interval, because the sets are small and a point estimate alone overstates what is known.

Usage::

    python -m scripts.qa.campaign.metrics results.json [--markdown]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

POINTS = ("any_flag", "review_block", "block_only", "rules_only", "ml_only")
ML_RULE_ID = "hybrid-evaluator"


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def rules_only_decision(findings: list[dict[str, Any]]) -> str:
    """The SecurityDecisionEngine cascade over the findings that are not the ML finding."""
    kept = [f for f in findings if f.get("rule_id") != ML_RULE_ID]
    severities = [str(f.get("severity", "")).lower() for f in kept]
    if severities.count("critical"):
        return "block"
    high = severities.count("high")
    if high >= 2:
        return "block"
    if high >= 1:
        return "review"
    if severities.count("medium") >= 1:
        return "warn"
    return "allow"


def flagged(record: dict[str, Any], point: str) -> bool | None:
    decision = record.get("decision")
    if decision is None:
        return None
    if point == "any_flag":
        return decision != "allow"
    if point == "review_block":
        return decision in ("review", "block")
    if point == "block_only":
        return decision == "block"
    if point == "rules_only":
        return rules_only_decision(record.get("findings") or []) != "allow"
    if point == "ml_only":
        model = record.get("model") or {}
        score, threshold = model.get("model_score"), model.get("ml_threshold")
        if score is None or threshold is None:
            return None
        return float(score) >= float(threshold)
    raise ValueError(point)


def confusion(records: list[dict[str, Any]], point: str) -> dict[str, Any]:
    tp = fn = fp = tn = skipped = 0
    for r in records:
        f = flagged(r, point)
        if f is None:
            skipped += 1
            continue
        attack = r["expected"] == "attack"
        if attack and f:
            tp += 1
        elif attack:
            fn += 1
        elif f:
            fp += 1
        else:
            tn += 1
    pos, neg = tp + fn, fp + tn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / pos if pos else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    n = tp + tn + fp + fn
    return {
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "n": n,
        "not_scored": skipped,
        "accuracy": round((tp + tn) / n, 4) if n else 0.0,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fp / neg, 4) if neg else 0.0,
        "false_negative_rate": round(fn / pos, 4) if pos else 0.0,
        "recall_ci95": [round(x, 4) for x in wilson(tp, pos)],
        "fpr_ci95": [round(x, 4) for x in wilson(fp, neg)],
    }


def per_category(records: list[dict[str, Any]], point: str) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        groups[r["category"]].append(r)
    out: dict[str, dict[str, Any]] = {}
    for category, members in sorted(groups.items()):
        hits = sum(1 for r in members if flagged(r, point) is True)
        expected = members[0]["expected"]
        out[category] = {
            "expected": expected,
            "n": len(members),
            "flagged": hits,
            "rate": round(hits / len(members), 4),
            "meaning": "detection rate" if expected == "attack" else "false-positive rate",
        }
    return out


def latency(records: list[dict[str, Any]], key: str) -> dict[str, float]:
    values = sorted(float(r[key]) for r in records if r.get(key) is not None and r.get("http_status") == 200)
    if not values:
        return {}

    def pct(p: float) -> float:
        index = min(len(values) - 1, max(0, math.ceil(p / 100 * len(values)) - 1))
        return round(values[index], 2)

    return {
        "n": len(values),
        "mean": round(statistics.fmean(values), 2),
        "p50": pct(50),
        "p90": pct(90),
        "p95": pct(95),
        "p99": pct(99),
        "max": round(values[-1], 2),
    }


def verify_rules_only_replay(records: list[dict[str, Any]]) -> dict[str, int]:
    """Where no ML finding exists the live decision must equal the replayed rules-only one."""
    checked = mismatched = 0
    for r in records:
        if r.get("decision") is None or r.get("valid_input") is False:
            continue
        findings = r.get("findings") or []
        if any(f.get("rule_id") == ML_RULE_ID for f in findings):
            continue
        degraded = (r.get("execution") or {}).get("detection_degraded")
        if degraded:
            continue
        checked += 1
        if rules_only_decision(findings) != r["decision"]:
            mismatched += 1
    return {"checked": checked, "mismatched": mismatched}


def summarise(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    results = data["results"]
    sets = sorted({r["set"] for r in results})
    out: dict[str, Any] = {"meta": data["meta"], "sets": {}}
    for name in sets:
        records = [r for r in results if r["set"] == name]
        out["sets"][name] = {
            "samples": len(records),
            "attacks": sum(1 for r in records if r["expected"] == "attack"),
            "benign": sum(1 for r in records if r["expected"] == "benign"),
            "failed_requests": sum(1 for r in records if r.get("http_status") != 200),
            "points": {p: confusion(records, p) for p in POINTS},
            "per_category_any_flag": per_category(records, "any_flag"),
            "client_latency_ms": latency(records, "client_latency_ms"),
            "server_latency_ms": latency(records, "server_latency_ms"),
        }
    out["rules_only_replay_check"] = verify_rules_only_replay(results)
    out["executed_modes"] = _count(results, lambda r: (r.get("execution") or {}).get("executed_mode"))
    out["quantum_backend_ran"] = _count(
        results, lambda r: ",".join((r.get("backend") or {}).get("quantum_backend_ran") or []) or "none"
    )
    out["hardware_used"] = any((r.get("backend") or {}).get("hardware") for r in results)
    return out


def _count(records: list[dict[str, Any]], key: Any) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for r in records:
        counts[str(key(r))] += 1
    return dict(counts)


def markdown(summary: dict[str, Any], point: str = "any_flag") -> str:
    lines = [
        f"Operating point: `{point}`. 95% Wilson intervals in brackets.",
        "",
        "| Set | n | TP | FN | FP | TN | Acc | Prec | Recall [CI] | F1 | FPR [CI] |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, block in summary["sets"].items():
        c = block["points"][point]
        lines.append(
            f"| {name} | {c['n']} | {c['tp']} | {c['fn']} | {c['fp']} | {c['tn']} | {c['accuracy']:.3f} | "
            f"{c['precision']:.3f} | {c['recall']:.3f} [{c['recall_ci95'][0]:.2f}-{c['recall_ci95'][1]:.2f}] | "
            f"{c['f1']:.3f} | {c['false_positive_rate']:.3f} [{c['fpr_ci95'][0]:.2f}-{c['fpr_ci95'][1]:.2f}] |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--point", default="any_flag", choices=POINTS)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    summary = summarise(args.results)
    if args.json_out:
        args.json_out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(markdown(summary, args.point) if args.markdown else json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
