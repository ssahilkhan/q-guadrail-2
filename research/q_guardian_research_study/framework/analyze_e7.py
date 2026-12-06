"""E7 analysis per research/E7_PREREGISTRATION.md. No fitting here. Unit of inference = seed-level mean of per-fold AUC differences (paired by family, n, seed).
CAVEAT recorded with the results: seeds re-split / re-subsample the same fixed pools (JBB has only 100 per class, so every seed uses all rows),
so the CI over seeds reflects split variance, NOT sampling variance of the benchmark; it is anti-conservative for any claim of advantage."""
import glob, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from scipy.stats import wilcoxon
import tracker as T

ROOT = Path(__file__).resolve().parents[1]; rng = np.random.default_rng(20261205); B = 10000
FAMS = ["deepset", "jackhhao", "spml", "jbb", "trustair"]; QK = ["angle", "zz1", "zz2", "proj_zz2"]
run = T.Run("E7_analysis", dict(preregistration="research/E7_PREREGISTRATION.md", bootstrap=B, unit="seed-level mean over folds"), 20261205, backend="none (analysis)", model_version="n/a")


def load(scheme):
    d = sorted(glob.glob(str(ROOT / "runs" / f"*E7_qkernel_{scheme}")))
    if not d: return None, None
    return pd.read_parquet(Path(d[-1]) / "results.parquet"), pd.read_parquet(Path(d[-1]) / "diagnostics.parquet")


def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p); adj = np.empty(m); run_max = 0.0
    for k, i in enumerate(o):
        run_max = max(run_max, (m - k) * p[i]); adj[i] = min(1.0, run_max)
    return adj


def paired(R, a, b, fam, n):
    """seed-level paired differences (a - b) of outer AUC; returns array over seeds"""
    x = R[(R.fam == fam) & (R.n_qubits == n) & (R.shots == 0)]
    A = x[x.model == a].groupby("seed").outer_auc.mean(); Bm = x[x.model == b].groupby("seed").outer_auc.mean()
    return (A - Bm).dropna().values


def summarize(d):
    if len(d) == 0: return dict(mean_diff=np.nan, lo=np.nan, hi=np.nan, p=np.nan, n_seeds=0)
    bs = rng.choice(d, size=(B, len(d)), replace=True).mean(1)
    try: p = float(wilcoxon(d).pvalue) if np.any(d != 0) else 1.0
    except Exception: p = np.nan
    return dict(mean_diff=float(d.mean()), lo=float(np.percentile(bs, 2.5)), hi=float(np.percentile(bs, 97.5)), p=p, n_seeds=len(d))


out_md, tabs = [], {}
for scheme in ("infam", "lodo"):
    R, Dg = load(scheme)
    if R is None: continue
    R = R[R.group != "timing"]; Rt = load(scheme)[0]; Rt = Rt[Rt.model == "_timing"]
    ns = sorted(R.n_qubits.unique()); fams = [f for f in FAMS if f in set(R.fam)]
    # ---- mean outer AUC table
    m = R[(R.shots == 0)].groupby(["fam", "n_qubits", "model"]).outer_auc.mean().reset_index()
    m.to_csv(run.dir / f"{scheme}_mean_outer_auc.csv", index=False)
    # ---- primary: best quantum vs best classical (each chosen by inner CV inside every outer fold)
    prim = []
    for fam in fams:
        for n in ns:
            prim.append(dict(fam=fam, n_qubits=n, **summarize(paired(R, "BEST_QUANTUM", "BEST_CLASSICAL", fam, n)),
                             auc_q=float(R[(R.fam == fam) & (R.n_qubits == n) & (R.model == "BEST_QUANTUM")].outer_auc.mean()), auc_c=float(R[(R.fam == fam) & (R.n_qubits == n) & (R.model == "BEST_CLASSICAL")].outer_auc.mean())))
        # family-level: seed-level mean over n
        per_n = [paired(R, "BEST_QUANTUM", "BEST_CLASSICAL", fam, n) for n in ns]; k = min(len(x) for x in per_n)
        prim.append(dict(fam=fam, n_qubits="all", **summarize(np.mean([x[:k] for x in per_n], axis=0)),
                         auc_q=float(R[(R.fam == fam) & (R.model == "BEST_QUANTUM")].outer_auc.mean()), auc_c=float(R[(R.fam == fam) & (R.model == "BEST_CLASSICAL")].outer_auc.mean())))
    P = pd.DataFrame(prim); P.to_csv(run.dir / f"{scheme}_primary.csv", index=False)
    # ---- matched secondary: each quantum kernel vs RBF-SVM; Holm over all cells
    sec = []
    for fam in fams:
        for n in ns:
            for q in QK:
                sec.append(dict(fam=fam, n_qubits=n, kernel=q, **summarize(paired(R, q, "RBF-SVM", fam, n))))
    S = pd.DataFrame(sec); S["p_holm"] = holm(S.p.fillna(1.0).values); S.to_csv(run.dir / f"{scheme}_matched_vs_rbf.csv", index=False)
    # ---- diagnostics
    if Dg is not None and len(Dg):
        dg = Dg.groupby(["kernel", "n_qubits"])[["offdiag_mean", "offdiag_var", "kta", "geo_diff_vs_rbf", "sqrt_N"]].mean().reset_index(); dg.to_csv(run.dir / f"{scheme}_diagnostics.csv", index=False)
    else: dg = None
    # ---- shot noise (infam, n=5)
    sh = None
    if scheme == "infam":
        s = R[(R.model.str.endswith("_shots")) & (R.n_qubits == 5)].copy(); s["kernel"] = s.model.str.replace("_shots", "")
        base = R[(R.shots == 0) & (R.fold == 0) & (R.n_qubits == 5) & (R.model.isin(["angle", "zz2"]))][["fam", "seed", "model", "outer_auc"]].rename(columns={"model": "kernel", "outer_auc": "auc_noiseless"})
        sh = s.merge(base, on=["fam", "seed", "kernel"]).groupby(["kernel", "shots"]).agg(auc_shots=("outer_auc", "mean"), auc_noiseless=("auc_noiseless", "mean"), n=("outer_auc", "size")).reset_index(); sh.to_csv(run.dir / "shot_noise.csv", index=False)
    # ---- timing
    tm = Rt.groupby("n_qubits").agg(classical_s=("inner_auc", "mean"), quantum_s=("outer_auc", "mean")).reset_index()
    # ---- markdown
    t = {"infam": "Within-family nested CV (outer 5-fold, 20 seeds)", "lodo": "Leave-one-family-out (10 seeds)"}[scheme]
    out_md.append(f"\n### E7 — {t}\n")
    out_md.append("Mean outer-fold ROC-AUC on identical PCA features (n = number of qubits = PCA components); BEST = chosen within group by inner-CV AUC inside each outer fold.\n")
    cols = ["LR", "LinSVM", "RBF-SVM", "Poly-SVM", "RF", "MLP", "angle", "zz1", "zz2", "proj_zz2", "BEST_CLASSICAL", "BEST_QUANTUM"]
    out_md.append("| Family | n | " + " | ".join(cols) + " |\n|" + "---|" * (len(cols) + 2))
    for fam in fams:
        for n in ns:
            r = m[(m.fam == fam) & (m.n_qubits == n)].set_index("model").outer_auc
            out_md.append(f"| {fam} | {n} | " + " | ".join(f"{r.get(c, np.nan):.3f}" for c in cols) + " |")
    out_md.append("\n**Primary comparison** (best quantum − best classical; mean over seeds, 95% bootstrap CI over seeds, Wilcoxon p over seeds):\n\n| Family | n | AUC quantum | AUC classical | Difference [95% CI] | Wilcoxon p |\n|---|---|---|---|---|---|")
    for _, r in P.iterrows():
        out_md.append(f"| {r.fam} | {r.n_qubits} | {r.auc_q:.3f} | {r.auc_c:.3f} | {r.mean_diff:+.3f} [{r.lo:+.3f}, {r.hi:+.3f}] | {r.p:.3g} |")
    out_md.append("\n**Matched secondary** (each quantum kernel − RBF-SVM; Holm-adjusted p across all cells of this table):\n\n| Family | n | Kernel | Difference [95% CI] | p (Holm) |\n|---|---|---|---|---|")
    for _, r in S.iterrows():
        out_md.append(f"| {r.fam} | {r.n_qubits} | {r.kernel} | {r.mean_diff:+.3f} [{r.lo:+.3f}, {r.hi:+.3f}] | {r.p_holm:.3g} |")
    if dg is not None:
        out_md.append("\n**Kernel diagnostics** (selected configuration, first outer fold of seeds 0–4, mean): off-diagonal mean/variance of the Gram, kernel-target alignment, geometric difference g(K_RBF‖K_q) (compare with √N).\n\n| Kernel | n | offdiag mean | offdiag var | KTA | geometric diff. | √N |\n|---|---|---|---|---|---|---|")
        for _, r in dg.iterrows():
            out_md.append(f"| {r.kernel} | {r.n_qubits} | {r.offdiag_mean:.3f} | {r.offdiag_var:.4f} | {r.kta:.3f} | {r.geo_diff_vs_rbf:.1f} | {r.sqrt_N:.1f} |")
    if sh is not None:
        out_md.append("\n**Shot-noise study** (n=5, fold 0, seeds 0–4, all families; training Gram spectrum-clipped):\n\n| Kernel | Shots | AUC with shot noise | AUC noiseless (same fits) | n |\n|---|---|---|---|---|")
        for _, r in sh.iterrows(): out_md.append(f"| {r.kernel} | {int(r.shots)} | {r.auc_shots:.3f} | {r.auc_noiseless:.3f} | {int(r.n)} |")
    out_md.append("\n**Wall time per (family, seed) task, all five folds** (single process; classical grid vs quantum grid including exact statevector kernel construction):\n\n| n | classical s | quantum s |\n|---|---|---|")
    for _, r in tm.iterrows(): out_md.append(f"| {int(r.n_qubits)} | {r.classical_s:.1f} | {r.quantum_s:.1f} |")
    # ---- pre-registered decision rule
    adv = P[(P.n_qubits == "all") & (P.lo > 0)]
    out_md.append(f"\n**Decision rule (pre-registered):** families whose family-level primary CI lies entirely above 0: {', '.join(adv.fam) if len(adv) else 'none'}. " + ("" if len(adv) else "Result: no evidence of quantum advantage in this setting.") + "\n")
(run.dir / "e7_tables.md").write_text("\n".join(out_md), encoding="utf-8")
run.finish(dict(schemes_done=[s for s in ("infam", "lodo") if load(s)[0] is not None])); T.render_tracker_md(); print("done")
