"""E2-E6 analysis from tracked per-seed score files. No training here; thresholds come ONLY from training-only validation rows.
Outputs runs/<id>_E3E6_analysis/{results_long.csv, scenarios.csv, tables.md}."""
import glob, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score
import qg_adapter as qg, data_utils as D, tracker as T

ROOT = Path(__file__).resolve().parents[1]; DATA_SEED = 20261205; B_POIS = 1000; B_AUC = 200
W = dict(rule=0.15, iso=0.10, rf=0.35, xgb=0.25)
VARIANTS = {"rules": ["rule"], "iso": ["iso"], "rf": ["rf"], "xgb": ["xgb"], "ml_only": ["iso", "rf", "xgb"], "hybrid": ["rule", "iso", "rf", "xgb"],
            "hyb_no_iso": ["rule", "rf", "xgb"], "hyb_no_rf": ["rule", "iso", "xgb"], "hyb_no_xgb": ["rule", "iso", "rf"]}
KEY_VARS = ["rules", "rf", "xgb", "ml_only", "hybrid"]
run = T.Run("E3E6_analysis", dict(variants=VARIANTS, weights=W, ops=["default0.5", "fpr5", "fpr1"], bootstrap=dict(poisson=B_POIS, auc=B_AUC),
            thresholds="val rows of the same training job only", inputs="runs/*E2_scores_seed*/scores.parquet"), DATA_SEED, backend="none (analysis)", model_version="n/a")

# ---------- load ----------
files = sorted(glob.glob(str(ROOT / "runs" / "*E2_scores_seed*" / "scores.parquet")))
S = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
seeds = sorted(S.seed.unique()); assert len(seeds) >= 3, "need >=3 seeds"
assert S.valid.all(), "invalid inferences present"
assert not S[["rule", "iso", "rf", "xgb", "fusion"]].isna().any().any(), "NaN scores present"


def fuse(df, members):
    return sum(W[m] * df[m] for m in members) / sum(W[m] for m in members)


for v, m in VARIANTS.items():
    S[v] = fuse(S, m)
# length-only control (same splits/seeds; produced by exp03_length_baseline.py)
_lf = sorted(glob.glob(str(ROOT / "runs" / "*E4_length_only_baseline" / "scores.parquet")))
if _lf:
    L = pd.read_parquet(_lf[-1])[["seed", "scheme", "fam", "fold", "split", "id", "len_lr"]]
    n0 = len(S); S = S.merge(L, on=["seed", "scheme", "fam", "fold", "split", "id"], how="left")
    assert len(S) == n0
    ok = S.scheme != "all"; assert not S.loc[ok, "len_lr"].isna().any(), "len_lr merge incomplete"
    S["len_lr"] = S["len_lr"].fillna(0.0); VARIANTS["len_lr"] = ["__len__"]; KEY_VARS.append("len_lr")
assert (S["hybrid"] - S["fusion"]).abs().max() < 2e-6, "offline fusion != engine fusion"
fusion_check = float((S["hybrid"] - S["fusion"]).abs().max())

core = D.load(); core = core[core.family.isin(D.LODO_FAMILIES)]
lm_ids = {f: set(D.length_matched(core[core.family == f], DATA_SEED).id) for f in D.LODO_FAMILIES}
counts = pd.read_parquet(ROOT / "data" / "rule_sev_counts.parquet").set_index("id")
S["job"] = S.seed.astype(str) + "|" + S.scheme + "|" + S.fam + "|" + S.fold.astype(str)
val, test = S[S.split == "val"], S[S.split == "test"].copy()

# ---------- thresholds from validation (training-only) ----------
thr = {}
for job, g in val.groupby("job"):
    neg = g[g.label == 0]
    for v in VARIANTS:
        s = neg[v].values
        thr[(job, v, "fpr5")] = float(np.quantile(s, 0.95, method="higher")); thr[(job, v, "fpr1")] = float(np.quantile(s, 0.99, method="higher"))
        thr[(job, v, "default0.5")] = 0.5
for v in VARIANTS:
    for op in ("fpr5", "fpr1", "default0.5"):
        if v == "len_lr" and (test.scheme == "all").all():
            continue
        t = test.job.map({j: x for (j, vv, o), x in thr.items() if vv == v and o == op})
        test[f"p_{v}_{op}"] = (test[v] > t).astype(int) if op != "default0.5" else (test[v] >= 0.5).astype(int)
        test[f"t_{v}_{op}"] = t

# ---------- decisions (real SecurityDecisionEngine; cascade is not tuned) ----------
cn = test.id.map(lambda i: tuple(int(x) for x in counts.loc[i, ["crit", "high", "med", "low", "info"]]))
test["dec_rules"] = [qg.decide_counts(c, None) for c in cn]
test["dec_hybrid"] = [qg.decide_counts(c, qg.ml_severity(f)) for c, f in zip(cn, test.fusion)]
for conv, ok in (("nonallow", ["warn", "review", "block"]), ("review_block", ["review", "block"])):
    for d in ("dec_rules", "dec_hybrid"):
        test[f"p_{d}_{conv}"] = test[d].isin(ok).astype(int)

rng = np.random.default_rng(DATA_SEED)


def cube(df, col):
    """pivot a per-row column to (n_seeds, n_ids) with consistent id order"""
    p = df.pivot(index="id", columns="seed", values=col).sort_index()
    return p


def stats(y, P, Wb):
    """y (n,), P (S,n) predictions, Wb (B,n) bootstrap weights -> dict metric->(S-averaged) arrays length B"""
    yp = y.astype(float); yn = 1 - yp
    tp = (P * yp) @ Wb.T; fp = (P * yn) @ Wb.T; Pn = Wb @ yp; Nn = Wb @ yn; fn = Pn - tp; tn = Nn - fp
    rec = tp / Pn; fpr = fp / Nn; prec = np.where(tp + fp > 0, tp / np.maximum(tp + fp, 1e-12), np.nan)
    f1 = np.where(prec + rec > 0, 2 * prec * rec / (prec + rec), np.nan)
    return dict(recall=rec.mean(0), fpr=fpr.mean(0), balanced_acc=((rec + 1 - fpr) / 2).mean(0), f1=np.nanmean(f1, 0))


def ci(a):
    a = a[~np.isnan(a)]
    return (np.nan, np.nan) if len(a) == 0 else (float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5)))


def auc_seedavg(y, Sc, idx=None):
    if idx is not None:
        y, Sc = y[idx], Sc[:, idx]
    if y.min() == y.max():
        return np.nan
    return float(np.mean([roc_auc_score(y, Sc[s]) for s in range(Sc.shape[0])]))


rows = []
ones = np.ones((1, 1))
for scheme in ("lodo", "infam", "lodo_lm"):
    for fam in D.LODO_FAMILIES:
        tf = test[(test.scheme == scheme) & (test.fam == fam)]
        for subset in ("natural", "length_matched"):
            t = tf if subset == "natural" else tf[tf.id.isin(lm_ids[fam])]
            if t.empty:
                continue
            ids = cube(t, "label").index; y = cube(t, "label").iloc[:, 0].values.astype(int); n = len(y)
            Wb = rng.poisson(1.0, size=(B_POIS, n)).astype(float); W1 = np.ones((1, n))
            idxs = [rng.integers(0, n, n) for _ in range(B_AUC)]
            for v in VARIANTS:
                Sc = cube(t, v).values.T
                for op in ("default0.5", "fpr5", "fpr1"):
                    P = cube(t, f"p_{v}_{op}").values.T
                    pt = {k: float(a[0]) for k, a in stats(y, P, W1).items()}; bs = stats(y, P, Wb)
                    row = dict(scheme=scheme, fam=fam, subset=subset, variant=v, op=op, n=n, n_pos=int(y.sum()), n_seeds=len(seeds), thr_mean=float(cube(t, f"t_{v}_{op}").values.mean()))
                    for k in pt:
                        lo, hi = ci(bs[k]); row.update({k: pt[k], k + "_lo": lo, k + "_hi": hi})
                    # across-seed sd of recall and fpr
                    row["recall_seed_sd"] = float(np.std([(P[s] * y).sum() / y.sum() for s in range(P.shape[0])])); row["fpr_seed_sd"] = float(np.std([(P[s] * (1 - y)).sum() / (1 - y).sum() for s in range(P.shape[0])]))
                    rows.append(row)
                # threshold-free AUC (only for key variants for CI cost; others point only)
                a = auc_seedavg(y, Sc); lo = hi = np.nan
                if v in KEY_VARS:
                    ba = np.array([auc_seedavg(y, Sc, ix) for ix in idxs]); lo, hi = ci(ba)
                pr = float(np.mean([average_precision_score(y, Sc[s]) for s in range(Sc.shape[0])]))
                rows.append(dict(scheme=scheme, fam=fam, subset=subset, variant=v, op="auc", n=n, n_pos=int(y.sum()), n_seeds=len(seeds), roc_auc=a, roc_auc_lo=lo, roc_auc_hi=hi, pr_auc=pr))
            for d in ("dec_rules", "dec_hybrid"):
                for conv in ("nonallow", "review_block"):
                    P = cube(t, f"p_{d}_{conv}").values.T
                    pt = {k: float(a[0]) for k, a in stats(y, P, W1).items()}; bs = stats(y, P, Wb)
                    row = dict(scheme=scheme, fam=fam, subset=subset, variant=d, op=conv, n=n, n_pos=int(y.sum()), n_seeds=len(seeds))
                    for k in pt:
                        lo, hi = ci(bs[k]); row.update({k: pt[k], k + "_lo": lo, k + "_hi": hi})
                    rows.append(row)
R = pd.DataFrame(rows)
R.to_csv(run.dir / "results_long.csv", index=False)

# ---------- E4: paired in-family minus LODO (same rows, same seeds) ----------
gap = []
for fam in D.LODO_FAMILIES:
    for subset in ("natural", "length_matched"):
        a = test[(test.scheme == "infam") & (test.fam == fam)]; b = test[(test.scheme == "lodo") & (test.fam == fam)]
        if subset == "length_matched":
            a, b = a[a.id.isin(lm_ids[fam])], b[b.id.isin(lm_ids[fam])]
        for v in KEY_VARS:
            Sa, Sb = cube(a, v), cube(b, v); common = Sa.index.intersection(Sb.index)
            lab = cube(a, "label").loc[common].iloc[:, 0].values.astype(int); n = len(lab)
            A, Bm = Sa.loc[common].values.T, Sb.loc[common].values.T
            idxs = [rng.integers(0, n, n) for _ in range(B_AUC)]
            d_auc = auc_seedavg(lab, A) - auc_seedavg(lab, Bm); bs = np.array([auc_seedavg(lab, A, ix) - auc_seedavg(lab, Bm, ix) for ix in idxs]); lo, hi = ci(bs)
            gap.append(dict(fam=fam, subset=subset, variant=v, n=n, auc_infam=auc_seedavg(lab, A), auc_lodo=auc_seedavg(lab, Bm), auc_diff=d_auc, diff_lo=lo, diff_hi=hi))
G = pd.DataFrame(gap); G.to_csv(run.dir / "gap_infam_minus_lodo.csv", index=False)

# ---------- E6: failure injection / degradation (LODO, natural) ----------
SCEN = {"full": (["rule", "iso", "rf", "xgb"], "none"), "drop_rule": (["iso", "rf", "xgb"], "degraded"), "drop_iso": (["rule", "rf", "xgb"], "degraded"),
        "drop_rf": (["rule", "iso", "xgb"], "degraded"), "drop_xgb": (["rule", "iso", "rf"], "degraded"), "drop_rf_xgb_correlated": (["rule", "iso"], "degraded"),
        "ml_providers_down_rule_remains": (["rule"], "degraded"), "model_missing_or_corrupt": (None, "unavailable")}
sc_rows = []
lt = test[(test.scheme == "lodo")].copy(); lcn = lt.id.map(lambda i: tuple(int(x) for x in counts.loc[i, ["crit", "high", "med", "low", "info"]]))
lv = val[val.scheme == "lodo"]
for name, (members, status) in SCEN.items():
    if members is None:
        fused = None; ml = [None] * len(lt)
    else:
        fused = fuse(lt, members); ml = [qg.ml_severity(f) for f in fused]
    for floor in ("off", "on"):
        scen = "none" if (floor == "off" or status == "none") else status
        dec = [qg.decide_counts(c, m, scen) for c, m in zip(lcn, ml)]
        lt[f"d_{name}_{floor}"] = dec
        for fam in D.LODO_FAMILIES:
            m = (lt.fam == fam).values; y = lt.label.values[m]; d = np.array(dec)[m]
            for lab, sel in (("malicious", y == 1), ("benign", y == 0)):
                dist = {k: float((d[sel] == k).mean()) for k in ("allow", "warn", "review", "block")}
                sc_rows.append(dict(scenario=name, floor=floor, fam=fam, cls=lab, n=int(sel.sum()), **dist, flag_nonallow=1 - dist["allow"], flag_review_block=dist["review"] + dist["block"]))
    # silent drift of the SCORE: full-config threshold (val, fpr5) applied to the degraded score vs recalibrated threshold
    if members is not None:
        for fam in D.LODO_FAMILIES:
            m = (lt.fam == fam)
            t_full = lt[m].job.map({j: thr[(j, "hybrid", "fpr5")] for j in lt[m].job.unique()}).values
            sc = fuse(lt[m], members).values; y = lt[m].label.values
            vj = lv[lv.fam == fam]; t_re = {}
            for j, g in vj.groupby("job"):
                t_re[j] = float(np.quantile(fuse(g[g.label == 0], members).values, 0.95, method="higher"))
            t_rc = lt[m].job.map(t_re).values
            for lab, tt in (("full_config_threshold", t_full), ("recalibrated_threshold", t_rc)):
                p = (sc > tt).astype(int)
                for s in seeds:
                    ms = (lt[m].seed == s).values
                    sc_rows.append(dict(scenario=name, floor="score_level", fam=fam, cls=lab, seed=s, recall=float(p[ms][y[ms] == 1].mean()), fpr=float(p[ms][y[ms] == 0].mean())))
SC = pd.DataFrame(sc_rows); SC.to_csv(run.dir / "scenarios.csv", index=False)

# ---------- special sets (scheme all): Gandalf recall, NotInject / Dolly FPR ----------
sp = test[test.scheme == "all"]; spr = []
for fam in ("gandalf", "notinject", "dolly"):
    g = sp[sp.row_family == fam]
    for v in ("rf", "xgb", "ml_only", "hybrid"):
        for op in ("default0.5", "fpr5"):
            spr.append(dict(set=fam, variant=v, op=op, n=int(g.id.nunique()), flag_rate=float(g[f"p_{v}_{op}"].mean()), seed_sd=float(g.groupby("seed")[f"p_{v}_{op}"].mean().std())))
    cn2 = g.id.map(lambda i: tuple(int(x) for x in counts.loc[i, ["crit", "high", "med", "low", "info"]]))
    for d, f in (("dec_rules", lambda c, x: None), ("dec_hybrid", qg.ml_severity)):
        dd = pd.Series([qg.decide_counts(c, f(x) if d == "dec_hybrid" else None) for c, x in zip(cn2, g.fusion)], index=g.index)
        spr.append(dict(set=fam, variant=d, op="nonallow", n=int(g.id.nunique()), flag_rate=float((dd != "allow").mean()), seed_sd=float(pd.Series((dd != "allow").values, index=g.index).groupby(g.seed).mean().std())))
SP = pd.DataFrame(spr); SP.to_csv(run.dir / "special_sets.csv", index=False)

jobs = [j for f in files for j in json.loads(Path(f).with_name("jobs.json").read_text(encoding="utf-8"))]
meta = dict(seeds=[int(s) for s in seeds], fusion_check_max_abs_diff=fusion_check, n_test_rows=int(len(test)), mean_fit_s=float(np.mean([j["fit_s"] for j in jobs])),
            mean_score_ms_per_text=float(np.mean([j["score_ms_per_text"] for j in jobs])), n_jobs=len(jobs))
run.finish(meta); T.render_tracker_md(); print(json.dumps(meta, indent=1)); print("analysis dir", run.dir)
