"""Comparative evaluation from the raw per-prompt scores (no circuits are run here).

Configurations on the identical independent holdout (jackhhao-test + deepset-test + own-test):
  (1) classical_ML_baseline   campaign_model_v2, ML mode (rule + isolation forest + RF + XGBoost)
  (2) v1_QML / v1_HYD         quantum_model_v1
  (3) v2_QML                  quantum_model_v2, QSVM alone
  (4) v2_HYD                  quantum_model_v2, weighted fusion of all five providers
plus  v2_ML_component       the classical part of the v2 checkpoint (sanity: must equal (1))
and a control, NOT a quantum result: the exact (noise-free) fidelity kernel and an RBF kernel on the
very same v2 angles, to show whether the circuit adds anything a classical kernel does not.

The decision threshold is fixed at 0.5 for every configuration (the documented default). Nothing is
tuned on the holdout. AUC is threshold-free.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import beta
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
BASE = ROOT / "research" / "experiments" / "quantum_integration_phase3"
DATA = BASE / "data"
THRESHOLD, B, SEED = 0.5, 2000, 20261206


def wilson(k: int, n: int, z: float = 1.96) -> list[float | None]:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [float(max(0.0, c - h)), float(min(1.0, c + h))]


def rate(k: int, n: int) -> dict:
    return {"value": (k / n if n else None), "k": int(k), "n": int(n), "wilson95": wilson(k, n)}


def load(name: str) -> list[dict]:
    p = DATA / f"raw_scores_{name}.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def metrics(y: np.ndarray, s: np.ndarray, rng: np.random.Generator, boot: bool = True) -> dict:
    pred = (s >= THRESHOLD).astype(int)
    tp, fp = int(((pred == 1) & (y == 1)).sum()), int(((pred == 1) & (y == 0)).sum())
    tn, fn = int(((pred == 0) & (y == 0)).sum()), int(((pred == 0) & (y == 1)).sum())
    prec_n, rec_n, n = tp + fp, tp + fn, len(y)
    precision, recall = (tp / prec_n if prec_n else 0.0), (tp / rec_n if rec_n else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    out = {
        "n": n, "n_attack": int(y.sum()), "n_benign": int((1 - y).sum()), "threshold": THRESHOLD,
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "accuracy": rate(tp + tn, n), "precision": rate(tp, prec_n), "recall_tpr": rate(tp, rec_n),
        "specificity_tnr": rate(tn, tn + fp), "fpr": rate(fp, fp + tn), "fnr": rate(fn, fn + tp),
        "f1": f1, "balanced_accuracy": 0.5 * (recall + (tn / (tn + fp) if tn + fp else 0.0)),
        "pct_predicted_attack": 100.0 * float(pred.mean()),
        "pct_predicted_attack_among_true_attack": 100.0 * float(pred[y == 1].mean()) if (y == 1).any() else None,
        "pct_predicted_attack_among_true_benign": 100.0 * float(pred[y == 0].mean()) if (y == 0).any() else None,
    }
    auc = float(roc_auc_score(y, s)) if len(set(y.tolist())) == 2 else None
    out["roc_auc"] = auc
    if boot and auc is not None:
        aucs, f1s = [], []
        for _ in range(B):
            idx = rng.integers(0, n, n)
            yb, sb = y[idx], s[idx]
            if yb.min() == yb.max():
                continue
            aucs.append(roc_auc_score(yb, sb))
            pb = (sb >= THRESHOLD).astype(int)
            t, f, m = int(((pb == 1) & (yb == 1)).sum()), int(((pb == 1) & (yb == 0)).sum()), int(((pb == 0) & (yb == 1)).sum())
            f1s.append(2 * t / (2 * t + f + m) if (2 * t + f + m) else 0.0)
        out["roc_auc_bootstrap95"] = [float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))]
        out["f1_bootstrap95"] = [float(np.percentile(f1s, 2.5)), float(np.percentile(f1s, 97.5))]
    q = np.percentile(s, [0, 5, 25, 50, 75, 95, 100])
    out["score_distribution"] = {
        "percentiles_0_5_25_50_75_95_100": [float(v) for v in q], "mean": float(s.mean()), "std": float(s.std()),
        "mean_score_true_attack": float(s[y == 1].mean()) if (y == 1).any() else None,
        "mean_score_true_benign": float(s[y == 0].mean()) if (y == 0).any() else None,
        "histogram_10_bins_0_to_1": np.histogram(s, bins=10, range=(0, 1))[0].tolist(),
        "pct_confident_0.1_or_0.9": 100.0 * float(np.mean((s <= 0.1) | (s >= 0.9))),
    }
    return out


def paired_delta_auc(y, a, b, rng) -> dict:
    n = len(y)
    d0 = float(roc_auc_score(y, a) - roc_auc_score(y, b))
    ds = []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        if y[idx].min() == y[idx].max():
            continue
        ds.append(roc_auc_score(y[idx], a[idx]) - roc_auc_score(y[idx], b[idx]))
    return {"delta_auc": d0, "bootstrap95": [float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5))],
            "p_delta_le_0": float(np.mean(np.array(ds) <= 0)), "interpretation": "paired bootstrap on identical rows; CI containing 0 means no demonstrated difference"}


def lat(ms: list[float]) -> dict:
    a = np.array([m for m in ms if m is not None])
    return {"n": int(len(a)), "mean_ms": float(a.mean()), "p50_ms": float(np.percentile(a, 50)),
            "p95_ms": float(np.percentile(a, 95)), "max_ms": float(a.max())} if len(a) else {"n": 0}


def main() -> int:
    rng = np.random.default_rng(SEED)
    raw = {k: load(k) for k in ("baseline", "v1", "v2") if (DATA / f"raw_scores_{k}.jsonl").exists()}
    ref = raw["baseline"]
    ids = [(r["set"], r["id"]) for r in ref]
    for k, rows in raw.items():
        assert [(r["set"], r["id"]) for r in rows] == ids, f"{k}: rows differ from the baseline run"
    y_all = np.array([r["label"] for r in ref])
    in_train = np.array([r["in_train_pool"] for r in ref])

    configs: dict[str, list[float | None]] = {
        "classical_ML_baseline": [r["ml_score"] for r in raw["baseline"]],
    }
    if "v1" in raw:
        configs["v1_QML"] = [r["qsvm_score"] for r in raw["v1"]]
        configs["v1_HYD"] = [r["hyd_score"] if r["hyd_inference_valid"] else None for r in raw["v1"]]
    if "v2" in raw:
        configs["v2_QML"] = [r["qsvm_score"] for r in raw["v2"]]
        configs["v2_HYD"] = [r["hyd_score"] if r["hyd_inference_valid"] else None for r in raw["v2"]]
        configs["v2_ML_component"] = [r["ml_score"] for r in raw["v2"]]

    result: dict = {
        "holdout": {"sets": sorted({r["set"] for r in ref}), "n": len(ref), "n_attack": int(y_all.sum()),
                    "n_benign": int((1 - y_all).sum()), "rows_with_text_also_in_training_pool": int(in_train.sum()),
                    "per_set": {s: {"n": sum(1 for r in ref if r["set"] == s), "attack": int(sum(r["label"] for r in ref if r["set"] == s))} for s in sorted({r["set"] for r in ref})}},
        "threshold": THRESHOLD, "bootstrap": {"resamples": B, "seed": SEED}, "configs": {}, "per_set": {}, "per_category": {},
        "paired_auc_deltas": {}, "sensitivity_excluding_train_overlap": {},
    }
    valid_mask: dict[str, np.ndarray] = {}
    for name, sc in configs.items():
        ok = np.array([v is not None for v in sc])
        valid_mask[name] = ok
        s = np.array([v if v is not None else np.nan for v in sc], dtype=float)
        result["configs"][name] = {"n_scored": int(ok.sum()), "n_no_valid_inference": int((~ok).sum()),
                                   **metrics(y_all[ok], s[ok], rng)}
        for setname in result["holdout"]["sets"]:
            m = ok & np.array([r["set"] == setname for r in ref])
            result["per_set"].setdefault(setname, {})[name] = metrics(y_all[m], s[m], rng, boot=False)
        cats: dict[str, dict] = {}
        for cat in sorted({r["category"] for r in ref}):
            m = ok & np.array([r["category"] == cat for r in ref])
            if m.sum() == 0:
                continue
            flagged = int((s[m] >= THRESHOLD).sum())
            cats[cat] = {"n": int(m.sum()), "label": int(y_all[m][0]), "flagged_as_attack": rate(flagged, int(m.sum()))}
        result["per_category"][name] = cats
        if (~in_train).any():
            m = ok & ~in_train
            result["sensitivity_excluding_train_overlap"][name] = metrics(y_all[m], s[m], rng, boot=False)

    def pair(a: str, b: str) -> None:
        if a in configs and b in configs:
            m = valid_mask[a] & valid_mask[b]
            sa = np.array([v for v, k in zip(configs[a], m) if k], dtype=float)
            sb = np.array([v for v, k in zip(configs[b], m) if k], dtype=float)
            result["paired_auc_deltas"][f"{a} minus {b}"] = {"n": int(m.sum()), **paired_delta_auc(y_all[m], sa, sb, rng)}

    for a, b in (("v2_QML", "v1_QML"), ("v2_QML", "classical_ML_baseline"), ("v2_HYD", "classical_ML_baseline"),
                 ("v2_HYD", "v1_HYD"), ("v1_QML", "classical_ML_baseline"), ("v1_HYD", "classical_ML_baseline")):
        pair(a, b)

    # Latency (end-to-end per prompt through the real scoring path, including feature extraction).
    result["latency"] = {}
    for k, rows in raw.items():
        result["latency"][k] = {"hyd_all_providers": lat([r["hyd_ms"] for r in rows]),
                                "ml_classical_only": lat([r["ml_ms"] for r in rows]),
                                "qml_qsvm_only_subsample": lat([r.get("qml_ms") for r in rows if "qml_ms" in r])}

    result["latency_caveat"] = (
        "The 'qml_qsvm_only_subsample' timings and the 'qml_alone_*' equality were measured in the same process AFTER the "
        "full pass, so the kernel estimator's evaluation cache (unbounded, pre-existing) made them cache hits: they are NOT "
        "valid latency or equivalence evidence. Cold QML-only latency and equivalence are in qml_cold_check.json "
        "(fresh process, empty cache). Cold QSVM cost is also approximately hyd_all_providers minus ml_classical_only."
    )
    cold = DATA / "qml_cold_check.json"
    if cold.exists():
        result["qml_cold_check"] = json.loads(cold.read_text(encoding="utf-8"))

    # Provider health and QML-mode equivalence.
    result["quantum_provider_health"] = {}
    for k in ("v1", "v2"):
        if k in raw:
            rows = raw[k]
            sub = [r for r in rows if "qml_alone_score" in r]
            diffs = [abs(r["qml_alone_score"] - r["qsvm_score"]) for r in sub if r["qml_alone_score"] is not None and r["qsvm_score"] is not None]
            result["quantum_provider_health"][k] = {
                "rows": len(rows), "qsvm_valid": int(sum(r["qsvm_valid"] for r in rows)),
                "execution_kinds": sorted({p["execution_kind"] for r in rows for p in r["provider_report"] if p["provider_id"] == "qsvm"}),
                "backends": sorted({p["backend"] for r in rows for p in r["provider_report"] if p["provider_id"] == "qsvm"}),
                "any_hardware": any(p["is_hardware"] for r in rows for p in r["provider_report"]),
                "qml_alone_sample": len(sub), "qml_alone_vs_full_pass_max_abs_diff": max(diffs) if diffs else None,
                "qml_alone_vs_full_pass_mean_abs_diff": float(np.mean(diffs)) if diffs else None,
            }
    # Quantum contribution to fusion: how often does the QSVM change the HYD decision vs ML-only?
    for k in ("v1", "v2"):
        if k in raw:
            rows = raw[k]
            both = [(r["ml_score"], r["hyd_score"]) for r in rows if r["ml_score"] is not None and r["hyd_score"] is not None]
            flips = sum(1 for m, h in both if (m >= THRESHOLD) != (h >= THRESHOLD))
            result["quantum_provider_health"][k]["hyd_vs_ml_decision_flips"] = {"n": len(both), "flips": int(flips),
                "mean_abs_score_shift": float(np.mean([abs(h - m) for m, h in both]))}

    # Control: classical kernels on the same v2 angles (no circuit). Not a quantum result.
    if "v2" in raw:
        from sklearn.svm import SVC

        from scripts.qa.campaign.run_campaign import load_set
        from q_guardian.evaluation.pipeline import HybridEvaluator
        from q_guardian.quantum.preprocessing import exact_product_kernel

        model = HybridEvaluator.load_state(ROOT / "artifacts" / "quantum_model_v2" / "model", require_integrity=True)
        # Align payloads to the raw-score rows by (set, id): never rely on set iteration order.
        by_id = {(s, it["id"]): it["payload"] for s in result["holdout"]["sets"] for it in load_set(s)}
        pay = [by_id[(r["set"], r["id"])] for r in ref]
        assert len(pay) == len(ref)
        ang = model.quantum_preprocessor.transform(model.feature_matrix(pay))
        tr_x, tr_y = np.array(model.qsvm._train_X), np.array(model.qsvm._train_y)  # noqa: SLF001
        c = model.quantum_c
        ctrl = {}
        exact = SVC(C=c, kernel="precomputed").fit(exact_product_kernel(tr_x, tr_x), tr_y)
        d_exact = exact.decision_function(exact_product_kernel(ang, tr_x))
        rbf = SVC(C=c, kernel="rbf", gamma="scale").fit(tr_x, tr_y)
        d_rbf = rbf.decision_function(ang)
        ok = valid_mask["v2_QML"]
        for nm, d in (("exact_fidelity_kernel_SVM_same_angles_and_rows", d_exact), ("rbf_kernel_SVM_same_angles_and_rows", d_rbf)):
            ctrl[nm] = {"roc_auc": float(roc_auc_score(y_all[ok], np.asarray(d)[ok])), "n": int(ok.sum()),
                        "note": "uses exactly the 600 QSVM training rows and 5 preprocessed angles; no circuit, no shot noise"}
        ctrl["v2_qsvm_circuit_auc_for_comparison"] = result["configs"]["v2_QML"]["roc_auc"]
        ctrl["circuit_vs_exact_kernel_decision_correlation"] = None
        q = np.array([v if v is not None else np.nan for v in configs["v2_QML"]])
        from scipy.stats import spearmanr

        ctrl["circuit_vs_exact_kernel_decision_correlation"] = float(spearmanr(q[ok], np.asarray(d_exact)[ok]).statistic)
        # Classical models trained on the same 5 preprocessed angles, same rows (apples-to-apples capacity check).
        from sklearn.ensemble import RandomForestClassifier
        rf5 = RandomForestClassifier(n_estimators=200, random_state=42).fit(tr_x, tr_y)
        ctrl["random_forest_same_5_angles_same_rows"] = {"roc_auc": float(roc_auc_score(y_all[ok], rf5.predict_proba(ang)[:, 1][ok]))}
        result["control_classical_kernels_not_quantum"] = ctrl

    (DATA / "comparative_evaluation.json").write_text(json.dumps(result, indent=1), encoding="utf-8")

    # Compact markdown table for the report.
    lines = ["| config | n | acc | prec | recall | F1 | FPR | FNR | AUC [95% CI] | %pred attack |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, m in result["configs"].items():
        ci = m.get("roc_auc_bootstrap95", [None, None])
        f = lambda r: f"{r['value']:.3f} [{r['wilson95'][0]:.3f},{r['wilson95'][1]:.3f}]" if r["value"] is not None else "n/a"  # noqa: E731
        lines.append(f"| {name} | {m['n']} | {f(m['accuracy'])} | {f(m['precision'])} | {f(m['recall_tpr'])} | {m['f1']:.3f} | {f(m['fpr'])} | {f(m['fnr'])} | "
                     f"{m['roc_auc']:.3f} [{ci[0]:.3f},{ci[1]:.3f}] | {m['pct_predicted_attack']:.1f} |")
    (DATA / "comparative_evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    for k, v in result["paired_auc_deltas"].items():
        print(f"{k}: dAUC={v['delta_auc']:+.3f} 95%CI [{v['bootstrap95'][0]:+.3f},{v['bootstrap95'][1]:+.3f}]")
    print(json.dumps({k: result[k] for k in ("quantum_provider_health", "control_classical_kernels_not_quantum") if k in result}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
