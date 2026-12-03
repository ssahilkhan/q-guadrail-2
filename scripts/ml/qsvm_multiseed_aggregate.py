"""Aggregate artifacts/experiments/qsvm_multiseed/seed_*.json: mean, SD, 95% t-CI, paired diffs."""

import json
from pathlib import Path

import numpy as np
from scipy import stats

D = Path(__file__).resolve().parents[2] / "artifacts" / "experiments" / "qsvm_multiseed"
runs = sorted((json.load(open(p)) for p in D.glob("seed_*.json")), key=lambda r: r["seed"])
n = len(runs)
t = stats.t.ppf(0.975, n - 1)


def ci(v):
    v = np.asarray(v, float)
    sd = v.std(ddof=1)
    h = t * sd / np.sqrt(n)
    return {"mean": v.mean(), "sd": sd, "ci95": [v.mean() - h, v.mean() + h]}


out = {
    "n_seeds": n,
    "seeds": [r["seed"] for r in runs],
    "t_crit": t,
    "models": {},
    "paired_vs_qsvm": {},
}
models = ["qsvm", "exact_kernel", "rbf_svm", "rf", "xgb"]
for pool in ("test", "jbb"):
    for m in models:
        for k in ("f1", "roc_auc"):
            out["models"][f"{pool}.{m}.{k}"] = ci([r[pool][m][k] for r in runs])
    for m in models[1:]:
        for k in ("f1", "roc_auc"):
            d = [r[pool]["qsvm"][k] - r[pool][m][k] for r in runs]
            c = ci(d)
            c["p_ttest"] = float(stats.ttest_1samp(d, 0).pvalue)
            c["qsvm_wins"] = int(sum(x > 0 for x in d))
            out["paired_vs_qsvm"][f"{pool}.{m}.{k}"] = c
(D / "summary.json").write_text(json.dumps(out, indent=2, default=float))
print(f"n={n} seeds={out['seeds']} t={t:.3f}")
for key, v in out["models"].items():
    print(f"{key:24s} {v['mean']:.3f} ± {v['sd']:.3f}  CI [{v['ci95'][0]:.3f}, {v['ci95'][1]:.3f}]")
print("-- paired (QSVM minus baseline)")
for key, v in out["paired_vs_qsvm"].items():
    print(
        f"{key:24s} {v['mean']:+.3f} CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}] p={v['p_ttest']:.3g} wins={v['qsvm_wins']}/{n}"
    )
