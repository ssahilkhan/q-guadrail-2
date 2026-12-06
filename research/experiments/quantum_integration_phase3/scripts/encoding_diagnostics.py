"""Before-training encoding diagnostics: the v1 encoding recipe vs the Phase 3 preprocessing.

Reads the TRAINING pool only (jackhhao-train + deepset-train + own-dev); the held-out ``*-test`` sets
are not touched. Rows come from the same fit/validation split used for hyper-parameter selection.

v1 recipe (reproduced exactly as ``HybridEvaluator.fit`` did it): one ``StandardScaler`` fitted on the
whole pool, the first 5 columns, the first 200 rows in pool order, and the encoder's fixed hard clip
of standardised values to (-3, 3) mapped linearly onto (0, pi).

Outputs: ``data/encoding_diagnostics.json`` and ``plots/*.png``.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
BASE = ROOT / "research" / "experiments" / "quantum_integration_phase3"
(BASE / "plots").mkdir(parents=True, exist_ok=True)
(BASE / "data").mkdir(parents=True, exist_ok=True)

from sklearn.model_selection import train_test_split  # noqa: E402

from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.preprocessing import QuantumFeaturePreprocessor, exact_product_kernel  # noqa: E402

SEED, TRAIN_SETS = 42, ("jackhhao-train", "deepset-train", "own-dev")
V1_COLOR, V2_COLOR = "#D55E00", "#0072B2"  # Okabe-Ito vermillion / blue: distinguishable under CVD

texts, labels, src = [], [], []
for name in TRAIN_SETS:
    for item in load_set(name):
        texts.append(item["payload"])
        labels.append(1 if item["expected"] == "attack" else 0)
        src.append(name)
y = np.array(labels)
ev = HybridEvaluator(quantum=False)
X = ev.feature_matrix(texts)
names = list(ev.ml_features.feature_names)
strata = np.array([f"{s}|{l}" for s, l in zip(src, labels)])

z = np.load(BASE / "data" / "split_indices.npz")
fit_idx, val_idx = z["fit"], z["val"]
q_rows, _ = train_test_split(fit_idx, train_size=600, random_state=SEED, stratify=strata[fit_idx])
q_rows = np.sort(q_rows)
head200 = np.arange(len(y))[:200]  # v1: first 200 rows of the pool, unshuffled

# ── v1 encoding ──────────────────────────────────────────────────────────────
scaler = StandardScaler().fit(X)  # v1 fitted the scaler on every pool row
V1_COLS = list(range(5))


def v1_angles(rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    zz = scaler.transform(X[rows])[:, V1_COLS]
    return (np.clip(zz, -3.0, 3.0) + 3.0) / 6.0 * 3.14159, zz


def dist(a: np.ndarray) -> dict:
    p = np.percentile(a, [0, 1, 5, 25, 50, 75, 95, 99, 100])
    return {"min": float(p[0]), "p1": float(p[1]), "p5": float(p[2]), "p25": float(p[3]), "p50": float(p[4]),
            "p75": float(p[5]), "p95": float(p[6]), "p99": float(p[7]), "max": float(p[8]),
            "mean": float(a.mean()), "std": float(a.std())}


def kernel_stats(a: np.ndarray, yy: np.ndarray) -> dict:
    k = exact_product_kernel(a, a)
    off = k[np.triu_indices_from(k, 1)]
    eig = np.linalg.eigvalsh(k).clip(0)
    same = (yy[:, None] == yy[None, :])[np.triu_indices_from(k, 1)]
    sgn = np.where(yy == 1, 1.0, -1.0)
    return {
        "n_rows": int(len(a)), "n_pairs": int(len(off)), "mean": float(off.mean()), "std": float(off.std()),
        "quantiles_0_5_25_50_75_95_100": [float(np.percentile(off, q)) for q in (0, 5, 25, 50, 75, 95, 100)],
        "pct_gt_0.99": float(100 * np.mean(off > 0.99)), "pct_lt_0.01": float(100 * np.mean(off < 0.01)),
        "mean_within_class": float(off[same].mean()), "mean_between_class": float(off[~same].mean()),
        "effective_rank_participation_ratio": float(eig.sum() ** 2 / (eig**2).sum()),
        "kernel_target_alignment": float(sgn @ k @ sgn / (np.linalg.norm(k) * len(a))),
        "min_eigenvalue_exact": float(np.linalg.eigvalsh(k)[0]),
        "_offdiag": off,
    }


def describe_v1(rows: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray]:
    ang, zz = v1_angles(rows)
    per = {}
    for k, j in enumerate(V1_COLS):
        per[names[j]] = {
            "raw": dist(X[rows, j]), "standardised_z": dist(zz[:, k]), "angle": dist(ang[:, k]),
            "pct_clipped_by_hard_window": float(100 * np.mean(np.abs(zz[:, k]) > 3.0)),
            "pct_saturated_at_angle_0_or_pi": float(100 * np.mean((ang[:, k] < 1e-3) | (ang[:, k] > math.pi - 1e-3))),
            "n_distinct_raw": int(len(np.unique(X[rows, j]))), "n_distinct_angle": int(len(np.unique(np.round(ang[:, k], 9)))),
        }
    return {"per_feature": per, "n_rows": int(len(rows)), "n_distinct_encoded_samples": int(len(np.unique(np.round(ang, 9), axis=0)))}, ang, zz


report: dict = {"seed": SEED, "train_sets": TRAIN_SETS, "pool": int(len(y)), "pool_attack_fraction": float(y.mean()),
                "note": "Only the training pool is read. Held-out *-test sets are not touched."}
v1_train, a1_train, z1_train = describe_v1(head200)
v1_val, a1_val, _ = describe_v1(val_idx)
k1_train = kernel_stats(a1_train, y[head200])
k1_val = kernel_stats(a1_val[:600], y[val_idx][:600])
report["v1"] = {"recipe": "StandardScaler(all pool) | first 5 columns | hard clip (-3,3) -> (0,pi) | first 200 pool rows",
                "columns": [names[j] for j in V1_COLS], "qsvm_training_rows": v1_train, "validation_rows": v1_val,
                "kernel_qsvm_training_rows": {k: v for k, v in k1_train.items() if k != "_offdiag"},
                "kernel_validation_rows_first600": {k: v for k, v in k1_val.items() if k != "_offdiag"},
                "source_mix_of_training_rows": {s: int(sum(1 for i in head200 if src[i] == s)) for s in TRAIN_SETS},
                "attack_fraction_of_training_rows": float(y[head200].mean())}

pre = QuantumFeaturePreprocessor(n_features=5, squash_width=3.0).fit(X[q_rows], y[q_rows], names)
d2_train = pre.diagnostics(X[q_rows])
d2_val = pre.diagnostics(X[val_idx])
a2_train, a2_val = pre.transform(X[q_rows]), pre.transform(X[val_idx])
k2_train = kernel_stats(a2_train, y[q_rows])
k2_val = kernel_stats(a2_val[:600], y[val_idx][:600])
report["v2"] = {"recipe": "train-only per-feature log1p(if skewed)+robust centre/scale+tanh squash -> (0,pi); data-driven selection of 5 columns; 600 stratified fit rows",
                "columns": pre.fit_report["selected_names"], "fingerprint": pre.fingerprint(),
                "excluded_columns": pre.fit_report["excluded_columns"],
                "qsvm_training_rows": d2_train, "validation_rows": d2_val,
                "kernel_qsvm_training_rows": {k: v for k, v in k2_train.items() if k != "_offdiag"},
                "kernel_validation_rows_first600": {k: v for k, v in k2_val.items() if k != "_offdiag"},
                "source_mix_of_training_rows": {s: int(sum(1 for i in q_rows if src[i] == s)) for s in TRAIN_SETS},
                "attack_fraction_of_training_rows": float(y[q_rows].mean())}

# Verdict on whether the encoding is still collapsed: explicit, numeric, written into the report.
checks = {
    "v2_distinct_encoded_samples_vs_distinct_raw_rows": [d2_train["n_distinct_encoded_samples"], int(len(np.unique(X[q_rows][:, pre.selected], axis=0)))],
    "v2_max_pct_saturated_any_feature": max(f["pct_saturated_1e-3"] for f in d2_train["per_feature"].values()),
    "v2_kernel_pct_gt_0.99": k2_train["pct_gt_0.99"],
    "v2_kernel_effective_rank": k2_train["effective_rank_participation_ratio"],
    "v2_kernel_target_alignment": k2_train["kernel_target_alignment"],
    "v1_kernel_target_alignment": k1_train["kernel_target_alignment"],
}
checks["encoding_collapsed"] = bool(
    checks["v2_distinct_encoded_samples_vs_distinct_raw_rows"][0] < 0.9 * checks["v2_distinct_encoded_samples_vs_distinct_raw_rows"][1]
    or checks["v2_max_pct_saturated_any_feature"] > 20.0 or k2_train["pct_gt_0.99"] > 20.0
    or k2_train["effective_rank_participation_ratio"] < 2.0
)
report["collapse_check"] = checks
(BASE / "data" / "encoding_diagnostics.json").write_text(json.dumps(report, indent=1), encoding="utf-8")

# ── plots (dependency-free SVG; no plotting library is installed in the project environments) ──
def _svg_hist_panel(x0, y0, w, h, data, title, color, ymax, nbins=30):
    counts, edges = np.histogram(data, bins=nbins, range=(0, math.pi))
    bw = w / nbins
    out = [f'<text x="{x0}" y="{y0 - 6}" font-size="10" fill="#222">{title}</text>',
           f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="#888"/>']
    for i, c in enumerate(counts):
        bh = h * c / ymax
        out.append(f'<rect x="{x0 + i * bw + 0.5:.1f}" y="{y0 + h - bh:.1f}" width="{bw - 1:.1f}" height="{bh:.1f}" fill="{color}"/>')
    for t, lab in ((0, "0"), (math.pi / 2, "pi/2"), (math.pi, "pi")):
        out.append(f'<text x="{x0 + w * t / math.pi:.1f}" y="{y0 + h + 12}" font-size="9" fill="#444" text-anchor="middle">{lab}</text>')
    out.append(f'<text x="{x0 + w}" y="{y0 + 10}" font-size="9" fill="#444" text-anchor="end">max bin {int(counts.max())}</text>')
    return out


def write_svg(path, width, height, parts):
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
                    f'font-family="sans-serif"><rect width="100%" height="100%" fill="#fff"/>' + "".join(parts) + "</svg>", encoding="utf-8")


def legend(x, y, items):
    out = []
    for i, (c, t) in enumerate(items):
        out.append(f'<rect x="{x}" y="{y + i * 16}" width="12" height="12" fill="{c}"/><text x="{x + 18}" y="{y + i * 16 + 10}" font-size="11" fill="#222">{t}</text>')
    return out


sel = pre.fit_report["selected_names"]
parts = legend(10, 8, [(V1_COLOR, "v1 encoding: StandardScaler + hard clip(-3,3), first 5 columns, 200 head rows"),
                       (V2_COLOR, "v2 preprocessing: robust + tanh, train-only selection, 600 stratified rows")])
pw, ph = 170, 100
for k in range(5):
    parts += _svg_hist_panel(40 + k * (pw + 25), 70, pw, ph, a1_train[:, k], f"v1 col{k}: {names[V1_COLS[k]]}", V1_COLOR, max(1, len(a1_train)))
    parts += _svg_hist_panel(40 + k * (pw + 25), 230, pw, ph, a2_train[:, k], f"v2 col{k}: {sel[k]}", V2_COLOR, max(1, len(a2_train)))
parts.append('<text x="10" y="362" font-size="10" fill="#444">Each panel: histogram of the encoded Ry angle on the QSVM training rows; bar height is scaled so a full-height bar = 100% of rows.</text>')
write_svg(BASE / "plots" / "angle_distributions_v1_vs_v2.svg", 40 + 5 * (pw + 25), 372, parts)

# kernel distribution (two series, overlaid as step outlines + shaded bars)
bins = np.linspace(0, 1, 41)
h1, _ = np.histogram(k1_train["_offdiag"], bins=bins, density=True)
h2, _ = np.histogram(k2_train["_offdiag"], bins=bins, density=True)
ymax, W, H, X0, Y0 = max(h1.max(), h2.max()), 560, 260, 60, 50
parts = legend(10, 8, [(V1_COLOR, "v1 encoding"), (V2_COLOR, "v2 preprocessing")])
parts.append(f'<line x1="{X0}" y1="{Y0 + H}" x2="{X0 + W}" y2="{Y0 + H}" stroke="#888"/><line x1="{X0}" y1="{Y0}" x2="{X0}" y2="{Y0 + H}" stroke="#888"/>')
bw = W / 40
for series, color, op in ((h1, V1_COLOR, 0.65), (h2, V2_COLOR, 0.65)):
    for i, c in enumerate(series):
        bh = H * c / ymax
        parts.append(f'<rect x="{X0 + i * bw + 0.5:.1f}" y="{Y0 + H - bh:.1f}" width="{bw - 1:.1f}" height="{bh:.1f}" fill="{color}" fill-opacity="{op}"/>')
for t in (0, 0.25, 0.5, 0.75, 1.0):
    parts.append(f'<text x="{X0 + W * t:.1f}" y="{Y0 + H + 14}" font-size="10" fill="#444" text-anchor="middle">{t:g}</text>')
parts.append(f'<text x="{X0 + W / 2}" y="{Y0 + H + 32}" font-size="11" fill="#222" text-anchor="middle">pairwise fidelity kernel |&lt;phi(x)|phi(x\')&gt;|^2 (exact, off-diagonal pairs)</text>')
parts.append(f'<text x="14" y="{Y0 + H / 2}" font-size="11" fill="#222" transform="rotate(-90 14 {Y0 + H / 2})" text-anchor="middle">density</text>')
parts.append(f'<text x="{X0}" y="{Y0 - 6}" font-size="11" fill="#222">Pairwise state similarity on the QSVM training rows: v1 mean {k1_train["mean"]:.3f}, v2 mean {k2_train["mean"]:.3f}</text>')
write_svg(BASE / "plots" / "kernel_pairwise_distribution_v1_vs_v2.svg", X0 + W + 20, Y0 + H + 45, parts)

# saturation bars
clip1 = [v1_train["per_feature"][names[j]]["pct_clipped_by_hard_window"] for j in V1_COLS]
sat1 = [v1_train["per_feature"][names[j]]["pct_saturated_at_angle_0_or_pi"] for j in V1_COLS]
sat2 = [d2_train["per_feature"][n]["pct_saturated_1e-3"] for n in sel]
top = max(10.0, max(sat1 + sat2) * 1.15)
W, H, X0, Y0 = 520, 220, 50, 50
parts = legend(10, 8, [(V1_COLOR, "v1: % of rows at angle 0 or pi (hard-clipped)"), (V2_COLOR, "v2: % of rows within 0.1% of a range end")])
parts.append(f'<line x1="{X0}" y1="{Y0 + H}" x2="{X0 + W}" y2="{Y0 + H}" stroke="#888"/><line x1="{X0}" y1="{Y0}" x2="{X0}" y2="{Y0 + H}" stroke="#888"/>')
for k in range(5):
    gx = X0 + 20 + k * (W - 20) / 5
    for off, v, color in ((0, sat1[k], V1_COLOR), (36, sat2[k], V2_COLOR)):
        bh = H * v / top
        parts.append(f'<rect x="{gx + off:.1f}" y="{Y0 + H - bh:.1f}" width="32" height="{bh:.1f}" fill="{color}"/>'
                     f'<text x="{gx + off + 16:.1f}" y="{Y0 + H - bh - 3:.1f}" font-size="9" fill="#222" text-anchor="middle">{v:.1f}</text>')
    parts.append(f'<text x="{gx + 34:.1f}" y="{Y0 + H + 14}" font-size="10" fill="#444" text-anchor="middle">col {k}</text>')
parts.append(f'<text x="14" y="{Y0 + H / 2}" font-size="11" fill="#222" transform="rotate(-90 14 {Y0 + H / 2})" text-anchor="middle">% of training rows</text>')
write_svg(BASE / "plots" / "saturation_v1_vs_v2.svg", X0 + W + 20, Y0 + H + 30, parts)

print(json.dumps({"v1": {"distinct_encoded": v1_train["n_distinct_encoded_samples"], "n": v1_train["n_rows"],
                         "clipped_pct": clip1, "saturated_pct": sat1, "kernel": {k: v for k, v in report["v1"]["kernel_qsvm_training_rows"].items() if k != "quantiles_0_5_25_50_75_95_100"}},
                  "v2": {"distinct_encoded": d2_train["n_distinct_encoded_samples"], "n": d2_train["n_rows"], "saturated_pct": sat2,
                         "selected": pre.fit_report["selected_names"], "kernel": {k: v for k, v in report["v2"]["kernel_qsvm_training_rows"].items() if k != "quantiles_0_5_25_50_75_95_100"}},
                  "collapse_check": checks}, indent=1))
