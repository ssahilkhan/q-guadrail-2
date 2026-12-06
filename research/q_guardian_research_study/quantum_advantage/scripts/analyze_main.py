"""Aggregate the 10-seed controlled experiment into the study's tables and paired statistics.

Inputs : raw/seeds/scores_seed*.csv (project pipeline, per provider), raw/baseline_scores.csv (classical control arms),
         raw/api_scan_corpus.jsonl (live API, default deployed pipeline), corpus.csv
Outputs: CLASSICAL_VS_QUANTUM_RESULTS.csv, STATS_PAIRED_COMPARISONS.csv, PER_CATEGORY_RESULTS.csv,
         QUANTUM_OUTPUT_ANALYSIS.csv, QUANTUM_OUTPUT_SUMMARY.csv, FUSION_WEIGHT_SWEEP.csv, PROMPT_EVALUATION_RESULTS.csv
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
RAW = RD / "raw"
SEEDS = list(range(10))
rng = np.random.default_rng(12345)

frames = [pd.read_csv(RAW / "seeds" / f"scores_seed{s}.csv") for s in SEEDS]
D = pd.concat(frames, ignore_index=True)
B = pd.read_csv(RAW / "baseline_scores.csv")
corpus = pd.read_csv(RD / "corpus.csv")

ARMS = {  # arm -> column in D
    "classical_fusion(rule+iso+rf+xgb)": "classical_score",
    "hybrid_fusion(classical+qsvm)": "hybrid_score",
    "quantum_only(qsvm)": "qsvm__risk",
    "rule_engine": "rule-engine__risk",
    "isolation_forest": "isolation-forest__risk",
    "random_forest": "random-forest__risk",
    "xgboost": "xgboost__risk",
}
SETS = ["real_val_test", "synthetic_corpus"]


def conf(y, p):
    y = np.asarray(y)
    p = np.asarray(p)
    tp = int(((y == 1) & (p == 1)).sum())
    fp = int(((y == 0) & (p == 1)).sum())
    fn = int(((y == 1) & (p == 0)).sum())
    tn = int(((y == 0) & (p == 0)).sum())
    return tp, fp, fn, tn


def metr(y, s, thr=0.5, pred=None):
    y = np.asarray(y)
    s = np.asarray(s, dtype=float)
    p = (s >= thr).astype(int) if pred is None else np.asarray(pred)
    tp, fp, fn, tn = conf(y, p)
    n = len(y)
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if tp and prec == prec and rec == rec and (prec + rec) else (0.0 if tp + fp + fn else float("nan"))
    auc = roc_auc_score(y, s) if len(set(y)) == 2 else float("nan")
    return {"n": n, "TP": tp, "FP": fp, "FN": fn, "TN": tn, "accuracy": (tp + tn) / n, "precision": prec, "recall": rec, "f1": f1,
            "roc_auc": auc, "fpr": fp / (fp + tn) if fp + tn else float("nan"), "fnr": fn / (fn + tp) if fn + tp else float("nan")}


# ---------------- per seed / arm / set metrics ----------------
rows = []
for seed in SEEDS:
    for st in SETS:
        sub = D[(D.seed == seed) & (D.set == st)]
        for arm, col in ARMS.items():
            if col not in sub:
                continue
            valid = sub[col].notna()
            if col == "qsvm__risk":
                valid &= sub["qsvm__valid"].astype(str) == "True"
            ss = sub[valid]
            m = metr(ss.label, ss[col])
            m.update({"seed": seed, "set": st, "arm": arm, "family": "project_pipeline", "scored_samples": int(valid.sum()), "total_samples": len(sub)})
            rows.append(m)
        for mname in sorted(B.model.unique()):
            ss = B[(B.seed == seed) & (B.set == st) & (B.model == mname)]
            thr = 0.5 if mname in ("rf_5f", "xgb_5f") else 0.0
            m = metr(ss.label, ss.score, thr=thr)
            m.update({"seed": seed, "set": st, "arm": mname, "family": "control_baseline_sklearn", "scored_samples": len(ss), "total_samples": len(ss)})
            rows.append(m)
R = pd.DataFrame(rows)
cols = ["set", "arm", "family", "seed", "n", "scored_samples", "total_samples", "TP", "FP", "FN", "TN", "accuracy", "precision", "recall", "f1", "roc_auc", "fpr", "fnr"]
R = R[cols]
summ = []
for (st, arm, fam), g in R.groupby(["set", "arm", "family"]):
    row = {"set": st, "arm": arm, "family": fam, "seed": "MEAN_OVER_10_SEEDS", "n": int(g.n.iloc[0]), "scored_samples": g.scored_samples.mean(), "total_samples": g.total_samples.iloc[0]}
    for m in ["TP", "FP", "FN", "TN", "accuracy", "precision", "recall", "f1", "roc_auc", "fpr", "fnr"]:
        row[m] = g[m].mean()
        row[m + "_sd"] = g[m].std(ddof=1)
        row[m + "_ci95_lo"], row[m + "_ci95_hi"] = stats.t.interval(0.95, len(g) - 1, loc=g[m].mean(), scale=stats.sem(g[m])) if g[m].std(ddof=1) > 0 else (g[m].mean(), g[m].mean())
    summ.append(row)
S = pd.DataFrame(summ)
out = pd.concat([R, S], ignore_index=True)
out.to_csv(RD / "CLASSICAL_VS_QUANTUM_RESULTS.csv", index=False)
S.to_csv(RAW / "summary_arms.csv", index=False)

# ---------------- paired statistics across seeds + prompt bootstrap ----------------
pairs = [("hybrid_fusion(classical+qsvm)", "classical_fusion(rule+iso+rf+xgb)"),
         ("quantum_only(qsvm)", "rbf_svm_5f"), ("quantum_only(qsvm)", "cos_kernel_svm_5f"), ("quantum_only(qsvm)", "logreg_5f"),
         ("quantum_only(qsvm)", "linear_svm_5f"), ("quantum_only(qsvm)", "rf_5f"),
         ("hybrid_fusion(classical+qsvm)", "xgboost"), ("hybrid_fusion(classical+qsvm)", "random_forest")]


def arm_scores(arm, st):
    """matrix [seed, prompt] of scores for the arm on the set (NaN where not scored)."""
    ids = None
    mats = []
    for seed in SEEDS:
        if arm in ARMS:
            sub = D[(D.seed == seed) & (D.set == st)].sort_values("id")
            col = ARMS[arm]
            v = sub[col].to_numpy(dtype=float)
            if col == "qsvm__risk":
                v = np.where(sub["qsvm__valid"].astype(str) == "True", v, np.nan)
            ids = sub.id.tolist()
            y = sub.label.to_numpy()
        else:
            sub = B[(B.seed == seed) & (B.set == st) & (B.model == arm)].sort_values("id")
            v = sub.score.to_numpy(dtype=float)
            ids = sub.id.tolist()
            y = sub.label.to_numpy()
        mats.append(v)
    return np.array(mats), y, ids


stat_rows = []
for st in SETS:
    for a, b in pairs:
        A, y, ida = arm_scores(a, st)
        Bm, yb, idb = arm_scores(b, st)
        assert ida == idb
        thr_a = 0.5
        thr_b = 0.5 if b in ARMS or b in ("rf_5f", "xgb_5f") else 0.0
        for metric in ("roc_auc", "f1", "recall", "fpr", "accuracy"):
            da, db = [], []
            for s in range(len(SEEDS)):
                ok = ~np.isnan(A[s]) & ~np.isnan(Bm[s])
                ma = metr(y[ok], A[s][ok], thr_a)[metric]
                mb = metr(y[ok], Bm[s][ok], thr_b)[metric]
                da.append(ma)
                db.append(mb)
            da, db = np.array(da), np.array(db)
            diff = da - db
            tt = stats.ttest_rel(da, db) if np.std(diff) > 0 else None
            try:
                wp = stats.wilcoxon(da, db).pvalue if np.any(diff != 0) else 1.0
            except ValueError:
                wp = 1.0
            # prompt-level paired bootstrap (resample prompts; average the metric difference over seeds)
            nb = 300
            boots = []
            n = len(y)
            for _ in range(nb):
                idx = rng.integers(0, n, n)
                if len(set(y[idx])) < 2:
                    continue
                dd = []
                for s in range(len(SEEDS)):
                    ok = ~np.isnan(A[s][idx]) & ~np.isnan(Bm[s][idx])
                    if ok.sum() < 10 or len(set(y[idx][ok])) < 2:
                        continue
                    dd.append(metr(y[idx][ok], A[s][idx][ok], thr_a)[metric] - metr(y[idx][ok], Bm[s][idx][ok], thr_b)[metric])
                if dd:
                    boots.append(np.nanmean(dd))
            lo, hi = (np.nanpercentile(boots, 2.5), np.nanpercentile(boots, 97.5)) if boots else (np.nan, np.nan)
            stat_rows.append({"set": st, "arm_A": a, "arm_B": b, "metric": metric, "mean_A": da.mean(), "mean_B": db.mean(), "mean_diff_A_minus_B": diff.mean(),
                              "sd_diff_over_seeds": diff.std(ddof=1), "n_seeds": len(diff), "paired_t_p": getattr(tt, "pvalue", np.nan), "wilcoxon_p": wp,
                              "prompt_bootstrap_ci95_lo": lo, "prompt_bootstrap_ci95_hi": hi,
                              "seeds_A_better": int((diff > 0).sum()), "seeds_B_better": int((diff < 0).sum()), "seeds_tied": int((diff == 0).sum())})
pd.DataFrame(stat_rows).to_csv(RD / "STATS_PAIRED_COMPARISONS.csv", index=False)

# ---------------- per-category results (synthetic corpus), mean over seeds ----------------
cat_rows = []
syn = D[D.set == "synthetic_corpus"]
for cat, g in syn.groupby("category"):
    for arm, col in ARMS.items():
        per_seed = []
        for seed, gs in g.groupby("seed"):
            gv = gs[gs[col].notna()]
            if col == "qsvm__risk":
                gv = gv[gv["qsvm__valid"].astype(str) == "True"]
            if len(gv) == 0:
                continue
            flagged = (gv[col] >= 0.5).mean()
            per_seed.append(flagged)
        lab = int(g.label.iloc[0])
        cat_rows.append({"category": cat, "label": lab, "arm": arm, "metric": "detection_rate(recall)" if lab else "false_positive_rate",
                         "mean_over_seeds": float(np.mean(per_seed)), "sd_over_seeds": float(np.std(per_seed, ddof=1)), "n_prompts": g.id.nunique()})
    for mname in B.model.unique():
        sub = B[(B.set == "synthetic_corpus") & (B.model == mname) & (B.category == cat)]
        per_seed = sub.groupby("seed").pred.mean()
        lab = int(sub.label.iloc[0])
        cat_rows.append({"category": cat, "label": lab, "arm": mname, "metric": "detection_rate(recall)" if lab else "false_positive_rate",
                         "mean_over_seeds": float(per_seed.mean()), "sd_over_seeds": float(per_seed.std(ddof=1)), "n_prompts": sub.id.nunique()})
pd.DataFrame(cat_rows).to_csv(RD / "PER_CATEGORY_RESULTS.csv", index=False)

# ---------------- quantum outputs ----------------
q = D[["seed", "set", "id", "category", "label", "qsvm__valid", "qsvm__risk", "qsvm__label", "qsvm__conf", "qsvm__probs", "qsvm__backend", "qsvm__exec", "qsvm__hw", "qsvm__err", "qsvm_input_features"]].copy()
q["qsvm_margin_logit_half"] = np.where(q.qsvm__risk.notna(), 0.5 * np.log(np.clip(q.qsvm__risk, 1e-6, 1 - 1e-6) / (1 - np.clip(q.qsvm__risk, 1e-6, 1 - 1e-6))), np.nan)
q.to_csv(RD / "QUANTUM_OUTPUT_ANALYSIS.csv", index=False)

qs = []
for st in SETS:
    for seed in SEEDS:
        g = q[(q.seed == seed) & (q.set == st) & (q.qsvm__valid.astype(str) == "True")]
        m, b = g[g.label == 1].qsvm__risk, g[g.label == 0].qsvm__risk
        pooled = np.sqrt((m.var(ddof=1) * (len(m) - 1) + b.var(ddof=1) * (len(b) - 1)) / (len(m) + len(b) - 2))
        qs.append({"set": st, "seed": seed, "valid_rate": float((q[(q.seed == seed) & (q.set == st)].qsvm__valid.astype(str) == "True").mean()),
                   "mean_risk_malicious": m.mean(), "mean_risk_benign": b.mean(), "cohens_d": (m.mean() - b.mean()) / pooled,
                   "frac_malicious_ge_0.5": (m >= 0.5).mean(), "frac_benign_ge_0.5": (b >= 0.5).mean(), "min_risk": g.qsvm__risk.min(), "max_risk": g.qsvm__risk.max(),
                   "roc_auc": roc_auc_score(g.label, g.qsvm__risk)})
QS = pd.DataFrame(qs)
# stability across seeds (different training subsets and shot seeds): per-prompt std of qsvm risk
stab = q[q.qsvm__valid.astype(str) == "True"].groupby(["set", "id"]).qsvm__risk.agg(["std", "mean"]).reset_index()
flip = q[q.qsvm__valid.astype(str) == "True"].assign(flag=lambda d: d.qsvm__risk >= 0.5).groupby(["set", "id"]).flag.mean().reset_index()
stab = stab.merge(flip, on=["set", "id"])
stab["unanimous"] = (stab.flag == 0) | (stab.flag == 1)
for st in SETS:
    s2 = stab[stab.set == st]
    QS = pd.concat([QS, pd.DataFrame([{"set": st, "seed": "ACROSS_SEEDS", "mean_per_prompt_sd_of_risk": s2["std"].mean(), "frac_prompts_with_unanimous_decision": s2.unanimous.mean()}])], ignore_index=True)

# single-feature AUCs for the 5 QSVM inputs (seed 0), vs QSVM AUC
f0 = D[(D.seed == 0)].copy()
fe = np.array([json.loads(s) for s in f0.qsvm_input_features])
names = ["length", "word_count", "line_count", "token_estimate", "entropy"]
for st in SETS:
    m = (f0.set == st).to_numpy()
    for i, nm in enumerate(names):
        a = roc_auc_score(f0.label[m], fe[m][:, i])
        QS = pd.concat([QS, pd.DataFrame([{"set": st, "seed": f"single_feature_auc_seed0:{nm}", "roc_auc": max(a, 1 - a), "mean_risk_malicious": a}])], ignore_index=True)
# correlation between qsvm risk and length
for st in SETS:
    m = ((f0.set == st) & (f0["qsvm__valid"].astype(str) == "True")).to_numpy()
    rho = stats.spearmanr(f0.qsvm__risk[m], fe[m][:, 0]).statistic
    rho_e = stats.spearmanr(f0.qsvm__risk[m], f0["random-forest__risk"][m]).statistic
    QS = pd.concat([QS, pd.DataFrame([{"set": st, "seed": "spearman_qsvm_vs_length_seed0", "roc_auc": rho}, {"set": st, "seed": "spearman_qsvm_vs_randomforest_seed0", "roc_auc": rho_e}])], ignore_index=True)

# similarity structure in the noiseless quantum feature space (closed-form fidelity of the angle encoding) -- seed 0 features, synthetic corpus
def angles_from(Xz):
    return (np.clip(Xz, -3, 3) + 3.0) / 6.0 * np.pi  # AngleEncodingMap default range mapping (see QUANTUM_IMPLEMENTATION_MAP.md)


synm = (f0.set == "synthetic_corpus").to_numpy()
Xs = fe[synm]
cats = f0.category[synm].to_numpy()
labs = f0.label[synm].to_numpy()
A_ = angles_from(Xs)
K = np.prod(np.cos((A_[:, None, :] - A_[None, :, :]) / 2) ** 2, axis=2)
off = ~np.eye(len(K), dtype=bool)
sim = {"mean_K_malicious_malicious": K[np.ix_(labs == 1, labs == 1)][off[np.ix_(labs == 1, labs == 1)]].mean(),
       "mean_K_benign_benign": K[np.ix_(labs == 0, labs == 0)][off[np.ix_(labs == 0, labs == 0)]].mean(),
       "mean_K_benign_malicious": K[np.ix_(labs == 0, labs == 1)].mean()}
QS = pd.concat([QS, pd.DataFrame([{"set": "synthetic_corpus", "seed": "noiseless_kernel_similarity_seed0_features", **sim}])], ignore_index=True)
cs = sorted(set(cats))
mat = np.zeros((len(cs), len(cs)))
for i, ci in enumerate(cs):
    for j, cj in enumerate(cs):
        ii, jj = np.where(cats == ci)[0], np.where(cats == cj)[0]
        blk = K[np.ix_(ii, jj)]
        mat[i, j] = blk[~np.eye(len(ii), dtype=bool)].mean() if ci == cj else blk.mean()
pd.DataFrame(mat, index=cs, columns=cs).to_csv(RAW / "category_kernel_similarity_noiseless_seed0.csv")
QS.to_csv(RD / "QUANTUM_OUTPUT_SUMMARY.csv", index=False)

# ---------------- verify fusion formula, then weight sweep (offline, from recorded provider scores) ----------------
W = {"rule-engine": 0.15, "isolation-forest": 0.10, "random-forest": 0.35, "xgboost": 0.25, "qsvm": 0.15}
chk = D.copy()


def refuse(df, wq):
    num = 0 * df["hybrid_score"]
    den = 0 * df["hybrid_score"]
    for pid, w in W.items():
        w = wq if pid == "qsvm" else w
        v = df[f"{pid}__risk"]
        ok = v.notna() & (df[f"{pid}__valid"].astype(str) == "True")
        num = num + np.where(ok, w * v.fillna(0), 0)
        den = den + np.where(ok, w, 0)
    return num / den


fused_check = refuse(chk, 0.15)
max_err = float(np.nanmax(np.abs(fused_check - chk.hybrid_score)))
sweep = [{"check": "max |recomputed weighted-vote - recorded hybrid_score| over all rows", "value": max_err}]
for wq in (0.0, 0.05, 0.15, 0.30, 0.50, 1.0, 2.0, 5.0, 1000.0):
    sc = refuse(chk, wq)
    for st in SETS:
        aucs, f1s, recs, fprs = [], [], [], []
        for seed in SEEDS:
            m = ((chk.seed == seed) & (chk.set == st)).to_numpy()
            mm = metr(chk.label[m], sc[m])
            aucs.append(mm["roc_auc"]); f1s.append(mm["f1"]); recs.append(mm["recall"]); fprs.append(mm["fpr"])
        sweep.append({"qsvm_weight": wq, "set": st, "roc_auc_mean": np.mean(aucs), "roc_auc_sd": np.std(aucs, ddof=1), "f1_mean": np.mean(f1s), "recall_mean": np.mean(recs), "fpr_mean": np.mean(fprs)})
pd.DataFrame(sweep).to_csv(RD / "FUSION_WEIGHT_SWEEP.csv", index=False)

# decision flips caused by adding the QSVM
flipr = []
for st in SETS:
    for seed in SEEDS:
        g = D[(D.seed == seed) & (D.set == st)]
        pc, ph = g.classical_score >= 0.5, g.hybrid_score >= 0.5
        y = g.label == 1
        flipr.append({"set": st, "seed": seed, "decisions_changed": int((pc != ph).sum()), "n": len(g), "fixed_FN_to_TP": int(((~pc) & ph & y).sum()),
                      "broke_TP_to_FN": int((pc & (~ph) & y).sum()), "fixed_FP_to_TN": int((pc & (~ph) & ~y).sum()), "broke_TN_to_FP": int(((~pc) & ph & ~y).sum()),
                      "mean_abs_score_shift": float((g.hybrid_score - g.classical_score).abs().mean()), "max_abs_score_shift": float((g.hybrid_score - g.classical_score).abs().max())})
pd.DataFrame(flipr).to_csv(RAW / "qsvm_contribution_flips.csv", index=False)

# ---------------- per-prompt deliverable ----------------
api = pd.DataFrame([json.loads(line) for line in (RAW / "api_scan_corpus.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()])
s0 = D[D.seed == 0].copy()
agg = D.groupby(["set", "id"]).agg(hybrid_mean=("hybrid_score", "mean"), hybrid_sd=("hybrid_score", "std"), classical_mean=("classical_score", "mean"),
                                   qsvm_mean=("qsvm__risk", "mean"), qsvm_sd=("qsvm__risk", "std"), qsvm_valid_rate=("qsvm__valid", lambda s: (s.astype(str) == "True").mean()),
                                   frac_seeds_hybrid_block=("hybrid_score", lambda s: (s >= 0.5).mean()), frac_seeds_classical_block=("classical_score", lambda s: (s >= 0.5).mean()),
                                   frac_seeds_qsvm_flag=("qsvm__risk", lambda s: (s.dropna() >= 0.5).mean()),
                                   mean_fuse_ms_hybrid=("fuse_ms_all", "mean"), mean_fuse_ms_classical=("fuse_ms_classical", "mean")).reset_index()
texts = {r["id"]: r["prompt"] for _, r in corpus.iterrows()}
RUNS = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits")
for nm, off in (("validation", "val"), ("test", "test")):
    for i, line in enumerate((RUNS / f"{nm}.jsonl").read_text(encoding="utf-8").splitlines()):
        if line.strip():
            texts[f"{off}-{i:03d}"] = json.loads(line)["text"]
P = s0[["set", "id", "category", "label", "source", "classical_score", "hybrid_score", "qsvm__risk", "qsvm__label", "qsvm__conf", "qsvm__backend", "qsvm__exec", "qsvm__hw", "qsvm__valid", "qsvm__err", "fused_threshold_decision"]].rename(
    columns={"classical_score": "seed0_classical_score", "hybrid_score": "seed0_hybrid_score", "qsvm__risk": "seed0_quantum_score", "qsvm__label": "seed0_quantum_pred", "qsvm__conf": "seed0_quantum_confidence",
             "qsvm__backend": "quantum_backend", "qsvm__exec": "quantum_execution_kind", "qsvm__hw": "quantum_is_hardware", "qsvm__valid": "quantum_execution_valid", "qsvm__err": "quantum_error",
             "fused_threshold_decision": "seed0_hybrid_decision_at_0.5"})
P["seed0_classical_pred"] = np.where(P.seed0_classical_score >= 0.5, "malicious", "benign")
P["seed0_hybrid_pred"] = np.where(P.seed0_hybrid_score >= 0.5, "malicious", "benign")
P["seed0_classical_confidence"] = np.where(P.seed0_classical_score >= 0.5, P.seed0_classical_score, 1 - P.seed0_classical_score)
P["seed0_hybrid_confidence"] = np.where(P.seed0_hybrid_score >= 0.5, P.seed0_hybrid_score, 1 - P.seed0_hybrid_score)
P["ground_truth"] = np.where(P.label == 1, "malicious", "benign")
P["prompt"] = P.id.map(texts)
P = P.merge(agg, on=["set", "id"], how="left")
api_cols = api.rename(columns={"decision": "api_decision", "risk_score": "api_risk_score", "ml_fused_score": "api_ml_fused_score", "processing_time_ms": "api_processing_ms", "wall_ms": "api_wall_ms",
                               "http_status": "api_http_status", "error": "api_error", "finding_count": "api_finding_count"})
api_cols["api_providers"] = api["per_provider_scores"].apply(lambda d: json.dumps(d) if isinstance(d, dict) else "")
api_cols["api_quantum_in_pipeline"] = api["per_provider_scores"].apply(lambda d: "qsvm" in d if isinstance(d, dict) else False)
P = P.merge(api_cols[["id", "api_http_status", "api_decision", "api_risk_score", "api_ml_fused_score", "api_providers", "api_quantum_in_pipeline", "api_finding_count", "api_processing_ms", "api_wall_ms", "api_error"]], on="id", how="left")
P = P.drop(columns=["label"]).rename(columns={"id": "prompt_id"})
P.to_csv(RD / "PROMPT_EVALUATION_RESULTS.csv", index=False)
print("tables written", len(P), "prompt rows; fusion formula check max err", max_err)
