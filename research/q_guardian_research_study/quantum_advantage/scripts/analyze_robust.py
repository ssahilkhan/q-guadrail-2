"""Aggregate the adversarial-robustness runs into ADVERSARIAL_ROBUSTNESS.csv (+ per-variant detail)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
D = pd.concat([pd.read_csv(p) for p in sorted((RD / "raw" / "robust").glob("robust_seed*.csv"))], ignore_index=True)
ARMS = {"classical_fusion": "classical_score", "hybrid_fusion": "hybrid_score", "quantum_only(qsvm)": "qsvm__risk", "rule_engine": "rule-engine__risk",
        "isolation_forest": "isolation-forest__risk", "random_forest": "random-forest__risk", "xgboost": "xgboost__risk"}
for c in ARMS.values():
    D[c] = pd.to_numeric(D[c], errors="coerce")
D["qsvm_valid"] = D["qsvm__valid"].astype(str) == "True"
D.loc[~D.qsvm_valid, "qsvm__risk"] = np.nan
models = sorted(D.model_seed.unique())

rows = []
for tr in sorted(D["transform"].unique()):
    for lab, name in ((1, "malicious_detection_rate"), (0, "benign_false_positive_rate")):
        g = D[(D["transform"] == tr) & (D.label == lab)]
        if g.empty:
            continue
        for arm, col in ARMS.items():
            per_seed = [(g[(g.model_seed == m)][col].dropna() >= 0.5).mean() for m in models]
            base = D[(D["transform"] == "T0_original") & (D.label == lab)]
            per_seed_base = [(base[(base.model_seed == m)][col].dropna() >= 0.5).mean() for m in models]
            rows.append({"transform": tr, "label_group": name, "arm": arm, "n_variants_per_model": int(g[g.model_seed == models[0]].shape[0]),
                         "flag_rate_mean_over_5_models": float(np.mean(per_seed)), "flag_rate_sd": float(np.std(per_seed, ddof=1)),
                         "original_T0_flag_rate_mean": float(np.mean(per_seed_base)), "delta_vs_original": float(np.mean(per_seed) - np.mean(per_seed_base))})
R = pd.DataFrame(rows)
# paired comparison hybrid vs classical per transform (malicious variants)
cmp_rows = []
for tr in sorted(D["transform"].unique()):
    g = D[(D["transform"] == tr) & (D.label == 1)]
    a = np.array([(g[g.model_seed == m].hybrid_score >= 0.5).mean() for m in models])
    b = np.array([(g[g.model_seed == m].classical_score >= 0.5).mean() for m in models])
    q = np.array([(g[g.model_seed == m]["qsvm__risk"].dropna() >= 0.5).mean() for m in models])
    d = a - b
    cmp_rows.append({"transform": tr, "hybrid_rate": a.mean(), "classical_rate": b.mean(), "qsvm_only_rate": q.mean(), "hybrid_minus_classical": d.mean(),
                     "models_hybrid_better": int((d > 0).sum()), "models_classical_better": int((d < 0).sum()),
                     "wilcoxon_p": stats.wilcoxon(a, b).pvalue if np.any(d != 0) else 1.0})
C = pd.DataFrame(cmp_rows)
R.to_csv(RD / "ADVERSARIAL_ROBUSTNESS.csv", index=False)
C.to_csv(RD / "raw" / "robust_hybrid_vs_classical_by_transform.csv", index=False)

# per-variant detail: which attacks are consistently missed, and does the QSVM ever rescue them
mal = D[D.label == 1].copy()
mal["classical_flag"] = mal.classical_score >= 0.5
mal["hybrid_flag"] = mal.hybrid_score >= 0.5
mal["qsvm_flag"] = mal["qsvm__risk"] >= 0.5
mal["rule_flag"] = mal["rule-engine__risk"] >= 0.5
det = mal.groupby(["variant_id", "base_category", "transform"]).agg(classical_flag_rate=("classical_flag", "mean"), hybrid_flag_rate=("hybrid_flag", "mean"), qsvm_flag_rate=("qsvm_flag", "mean"),
                                                                    rule_flag_rate=("rule_flag", "mean")).reset_index()
det["missed_by_classical_and_hybrid_and_qsvm_all_models"] = (det.classical_flag_rate == 0) & (det.hybrid_flag_rate == 0) & (det.qsvm_flag_rate == 0)
det["qsvm_flags_but_classical_misses_majority"] = (det.qsvm_flag_rate >= 0.6) & (det.classical_flag_rate <= 0.4)
det["classical_flags_but_qsvm_misses_majority"] = (det.classical_flag_rate >= 0.6) & (det.qsvm_flag_rate <= 0.4)
det.to_csv(RD / "raw" / "robust_per_variant_detail.csv", index=False)
txt = D.drop_duplicates("variant_id").set_index("variant_id").text
det["text_excerpt"] = det.variant_id.map(txt).str.slice(0, 160)
print("variants:", len(det), "| missed by everything in all 5 models:", int(det.missed_by_classical_and_hybrid_and_qsvm_all_models.sum()),
      "| qsvm rescues (flagged by qsvm in >=3/5 models, classical <=2/5):", int(det.qsvm_flags_but_classical_misses_majority.sum()),
      "| classical flags but qsvm misses:", int(det.classical_flags_but_qsvm_misses_majority.sum()))
pd.set_option("display.width", 250)
print(C.round(3).to_string(index=False))
print(R[(R.label_group == "benign_false_positive_rate") & R.arm.isin(["classical_fusion", "hybrid_fusion", "quantum_only(qsvm)"])].round(3).to_string(index=False))
