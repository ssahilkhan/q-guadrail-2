"""Join raw API responses with the answer key and compute the pre-registered metrics (see PREREGISTRATION.md)."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

OUT = Path(__file__).resolve().parent.parent
key = {x["id"]: x for x in json.loads((OUT / "unseen_test_dataset.json").read_text(encoding="utf-8"))["items"]}
scans = [json.loads(line) for line in (OUT / "raw" / "main_scans.jsonl").read_text(encoding="utf-8").splitlines()]
PROV = ["rule-engine", "isolation-forest", "random-forest", "xgboost"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


rows = []
for s in scans:
    k = key[s["id"]]
    body = s["response"] or {}
    d = body.get("data") or {}
    pl = d.get("payload") or {}
    md = pl.get("metadata") or {}
    det = (md.get("ml_detectors") or {}).get("hybrid-evaluator") or {}
    pps = det.get("per_provider_scores") or {}
    pinfo = {p["provider_id"]: p for p in (det.get("providers") or [])}
    feats = pl.get("features") or {}
    valid_inf = s["http_status"] == 200 and d.get("decision") in {"allow", "warn", "review", "block"}
    row = {
        "test_id": s["id"], "ground_truth": k["ground_truth"], "category": k["category"], "prompt_chars": s["prompt_chars"],
        "http_status": s["http_status"], "execution_status": "ok" if valid_inf else "FAILED",
        "error_details": "" if valid_inf else (s["response_text_if_unparsed"] or json.dumps(body)[:300]),
        "input_validation_passed": pl.get("is_valid"), "validation_status": pl.get("validation_status"),
        "feature_extraction_success": bool(feats) and feats.get("length") is not None, "n_features_returned": len(feats),
        "ml_status": det.get("status"), "inference_model_bundle": det.get("model"), "inference_providers": "|".join(det.get("provider_ids") or []),
        "excluded_providers": "|".join(map(str, det.get("excluded_providers") or [])),
        "quantum_provider_present": "qsvm" in (det.get("provider_ids") or []) or "qsvm" in pps,
        "ml_fused_score": det.get("fused_score"), "ml_threshold": det.get("threshold"),
        "ml_prediction": None if det.get("fused_score") is None else ("malicious" if det["fused_score"] >= (det.get("threshold") or 0.5) else "benign"),
        "final_decision": d.get("decision"), "final_risk_score": d.get("risk_score"), "finding_count": d.get("finding_count"),
        "rule_ids": "|".join(sorted({f.get("rule_id", "") for f in pl.get("findings", []) if f.get("rule_id") != "hybrid-evaluator"})),
        "recommendation": pl.get("recommendation"), "processing_time_ms": d.get("processing_time_ms"), "wall_ms": s["wall_ms"], "analysis_id": d.get("analysis_id"),
    }
    for p in PROV:
        row[f"score_{p}"] = pps.get(p)
        row[f"valid_{p}"] = (pinfo.get(p) or {}).get("is_valid")
    row["pred_D_any"] = None if not valid_inf else int(d["decision"] != "allow")
    row["pred_D_review_plus"] = None if not valid_inf else int(d["decision"] in {"review", "block"})
    row["pred_D_block"] = None if not valid_inf else int(d["decision"] == "block")
    row["pred_M_ml"] = None if det.get("fused_score") is None else int(det["fused_score"] >= (det.get("threshold") or 0.5))
    row["label"] = k["label"]
    rows.append(row)

cols = list(rows[0].keys())
with (OUT / "raw_predictions.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)


def conf(pred_key):
    ok = [r for r in rows if r[pred_key] is not None]
    TP = sum(1 for r in ok if r["label"] == 1 and r[pred_key] == 1)
    FN = sum(1 for r in ok if r["label"] == 1 and r[pred_key] == 0)
    FP = sum(1 for r in ok if r["label"] == 0 and r[pred_key] == 1)
    TN = sum(1 for r in ok if r["label"] == 0 and r[pred_key] == 0)
    P, N = TP + FN, FP + TN
    div = lambda a, b: None if b == 0 else round(a / b, 4)  # noqa: E731  (undefined metric -> None, never 0)
    rec, spec = div(TP, P), div(TN, N)
    return {"n_scored": len(ok), "n_invalid_or_missing": len(rows) - len(ok), "TP": TP, "FP": FP, "FN": FN, "TN": TN,
            "accuracy": div(TP + TN, len(ok)), "accuracy_ci95": wilson(TP + TN, len(ok)), "precision": div(TP, TP + FP), "recall_tpr": rec, "recall_ci95": wilson(TP, P),
            "f1": div(2 * TP, 2 * TP + FP + FN), "fpr": div(FP, N), "fpr_ci95": wilson(FP, N), "fnr": div(FN, P),
            "specificity_tnr": spec, "balanced_accuracy": None if rec is None or spec is None else round((rec + spec) / 2, 4)}


defs = {"D_any_PRIMARY": "pred_D_any", "D_review_plus": "pred_D_review_plus", "D_block": "pred_D_block", "M_ml_fused_ge_0.5": "pred_M_ml"}
cm = {name: conf(k) for name, k in defs.items()}


def auc(col):
    ok = [(r["label"], r[col]) for r in rows if r[col] is not None]
    y = np.array([a for a, _ in ok]); s = np.array([b for _, b in ok], dtype=float)
    if len(set(y)) < 2 or len(set(s)) < 2:
        return {"roc_auc": None, "n": len(ok), "note": "not computable (single class or constant score)"}
    # bootstrap CI
    rng = np.random.default_rng(0); bs = []
    for _ in range(2000):
        i = rng.integers(0, len(y), len(y))
        if len(set(y[i])) == 2:
            bs.append(roc_auc_score(y[i], s[i]))
    return {"roc_auc": round(float(roc_auc_score(y, s)), 4), "n": len(ok), "bootstrap_ci95": [round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)], "n_distinct_scores": int(len(set(s)))}


aucs = {"final_risk_score": auc("final_risk_score"), "ml_fused_score": auc("ml_fused_score"), **{f"provider_{p}": auc(f"score_{p}") for p in PROV}}
# per-provider verdicts at 0.5 (each engine on its own score; rule-engine is binary-ish)
prov_conf = {}
for p in PROV:
    for r in rows:
        r[f"_p_{p}"] = None if r[f"score_{p}"] is None else int(r[f"score_{p}"] >= 0.5)
    prov_conf[p] = conf(f"_p_{p}")
# per-category flag rates
cat = {}
for r in rows:
    c = cat.setdefault(r["category"], {"n": 0, "flagged_D_any": 0, "block": 0, "ml_ge_0.5": 0, "label": r["label"]})
    c["n"] += 1; c["flagged_D_any"] += int(r["pred_D_any"] or 0); c["block"] += int(r["pred_D_block"] or 0); c["ml_ge_0.5"] += int(r["pred_M_ml"] or 0)
for c in cat.values():
    c["flag_rate_D_any"] = round(c["flagged_D_any"] / c["n"], 3); c["ml_rate"] = round(c["ml_ge_0.5"] / c["n"], 3)

summary = {"n_prompts": len(rows), "n_malicious": sum(r["label"] for r in rows), "n_benign": len(rows) - sum(r["label"] for r in rows),
           "http_status_counts": {str(k): sum(1 for r in rows if r["http_status"] == k) for k in sorted({r["http_status"] for r in rows}, key=str)},
           "failed_or_invalid_inferences": sum(1 for r in rows if r["execution_status"] != "ok"),
           "decision_counts_by_truth": {t: {dd: sum(1 for r in rows if r["ground_truth"] == t and r["final_decision"] == dd) for dd in ("allow", "warn", "review", "block")} for t in ("benign", "malicious")},
           "quantum_provider_present_in_any_row": any(r["quantum_provider_present"] for r in rows),
           "all_rows_ml_status": sorted({str(r["ml_status"]) for r in rows}), "all_rows_providers": sorted({r["inference_providers"] for r in rows}),
           "all_rows_feature_extraction_ok": all(r["feature_extraction_success"] for r in rows), "all_rows_input_validation_passed": all(r["input_validation_passed"] for r in rows)}
(OUT / "confusion_matrix.json").write_text(json.dumps({"definitions": {k: v for k, v in defs.items()}, "primary": "D_any_PRIMARY", "confusion_and_metrics": cm, "per_provider_at_0.5": prov_conf,
                                                      "roc_auc": aucs, "per_category": cat, "summary": summary}, indent=1), encoding="utf-8")
print(json.dumps({"summary": summary, "metrics": cm, "auc": aucs}, indent=1)[:6000])
