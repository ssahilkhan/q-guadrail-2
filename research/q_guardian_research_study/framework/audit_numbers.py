"""Numbers audit: recompute the headline numbers quoted in research/PAPER_DRAFT.md (sections 7-8) and research/EXPERIMENTAL_RESULTS.md
directly from raw run outputs (runs/*/scores.parquet, predictions.parquet, benchmark_v1.parquet), WITHOUT using the analysis CSVs, and compare with the
value written in the text. Reuses only the pinned shipped decision code (qg_adapter) and the length-matching helper (data_utils), which define the objects under test.
Usage: python -I audit_numbers.py   ->  writes research/NUMBERS_AUDIT.md and exits 1 if any MISMATCH.
Status per claim: OK (rounds equal), ROUND1 (differs by one unit in the last printed digit; borderline rounding), MISMATCH."""
import glob, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
import data_utils as D, qg_adapter as qg

ROOT = Path(__file__).resolve().parents[1]; SEED = 20261205
FAMS = D.LODO_FAMILIES; W = dict(rule=0.15, iso=0.10, rf=0.35, xgb=0.25)
rows = []


def chk(section, label, got, claim, dec):
    if got is None or (isinstance(got, float) and np.isnan(got)):
        rows.append((section, label, claim, "nan", "MISMATCH")); return
    r = round(float(got), dec); ok = abs(r - claim) < 10 ** -(dec + 3)
    near = abs(float(got) - claim) <= 1.0001 * 10 ** -dec and not ok
    rows.append((section, label, claim, f"{got:.{dec + 2}f}", "OK" if ok else ("ROUND1" if near else "MISMATCH")))


def fuse(df, m): return sum(W[k] * df[k] for k in m) / sum(W[k] for k in m)


# ---------------- load ----------------
bm = D.load(); core = bm[bm.family.isin(FAMS)]
lm_ids = {f: set(D.length_matched(core[core.family == f], SEED).id) for f in FAMS}
S = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs/*E2_scores_seed*/scores.parquet")))], ignore_index=True)
S["hybrid"] = fuse(S, ["rule", "iso", "rf", "xgb"]); S["ml_only"] = fuse(S, ["iso", "rf", "xgb"]); S["rules"] = S["rule"]
L = pd.read_parquet(sorted(glob.glob(str(ROOT / "runs/*E4_length_only_baseline/scores.parquet")))[-1])
S = S.merge(L[["seed", "scheme", "fam", "fold", "split", "id", "len_lr"]], on=["seed", "scheme", "fam", "fold", "split", "id"], how="left")
T = S[S.split == "test"].copy(); V = S[S.split == "val"].copy()
for d in (T, V): d["job"] = d.seed.astype(str) + "|" + d.scheme + "|" + d.fam + "|" + d.fold.astype(str)


def sub(scheme, fam, subset):
    t = T[(T.scheme == scheme) & (T.fam == fam)]
    return t if subset == "natural" else t[t.id.isin(lm_ids[fam])]


def auc_avg(t, col): return float(np.mean([roc_auc_score(g.label, g[col]) for _, g in t.groupby("seed")]))


def auc_common(scheme_a, scheme_b, fam, subset, col):
    a, b = sub(scheme_a, fam, subset), sub(scheme_b, fam, subset); c = set(a.id) & set(b.id)
    return auc_avg(a[a.id.isin(c)], col), auc_avg(b[b.id.isin(c)], col)


# ---------------- S1 length AUC and medians ----------------
claims_len = {"spml": (0.997, 412, 77), "jackhhao": (0.861, 1458, 230), "deepset": (0.811, 125, 42), "trustair": (0.687, 2037, 809), "jbb": (0.654, 82, 73)}
for f, (a, mm, mb) in claims_len.items():
    d = core[core.family == f]; chk("8.1", f"{f} length AUC", roc_auc_score(d.label, d.n_chars), a, 3)
    chk("8.1", f"{f} median chars malicious", d[d.label == 1].n_chars.median(), mm, 0); chk("8.1", f"{f} median chars benign", d[d.label == 0].n_chars.median(), mb, 0)
chk("8.1", "spml length-matched n", float(len(lm_ids["spml"])), 114, 0)
chk("7", "benchmark rows", float(len(bm)), 9781, 0); chk("7", "jbb n", float((core.family == "jbb").sum()), 200, 0)
man = json.loads((ROOT / "data/benchmark_v1_manifest.json").read_text())
chk("7", "exact duplicates removed", float(man["dropped"]["duplicates_total"]), 659, 0); chk("7", "label conflicts", float(man["dropped"]["label_conflict"]), 6, 0)
chk("7", "cross-family near-dup pairs", float(man["dropped"]["near_duplicate_pairs_cross_family"]), 79, 0); chk("7", "near-dup rows removed", float(man["dropped"]["near_duplicate_rows_removed"]), 61, 0)

# ---------------- E1 ----------------
P = pd.read_parquet(sorted(glob.glob(str(ROOT / "runs/*E1_rules_only/predictions.parquet")))[-1])
e1 = {"deepset": (.20, .003, .60), "jackhhao": (.59, .136, .73), "spml": (.21, .006, .60), "jbb": (.03, .030, .50), "trustair": (.45, .285, .58)}
for f, (r, fp, ba) in e1.items():
    d = P[P.family == f]; rec = d[d.label == 1].pred_nonallow.mean(); fpr = d[d.label == 0].pred_nonallow.mean()
    chk("8.2", f"E1 {f} recall", rec, r, 2); chk("8.2", f"E1 {f} FPR", fpr, fp, 3); chk("8.2", f"E1 {f} balanced acc", (rec + 1 - fpr) / 2, ba, 2)
for f, c in (("gandalf", .370), ("notinject", .062), ("dolly", .000)):
    chk("8.2", f"E1 {f} flag rate", P[P.family == f].pred_nonallow.mean(), c, 3)
chk("8.2", "E1 rule latency ms", json.loads((sorted(glob.glob(str(ROOT / "runs/*E1_rules_only/metrics.json")))[-1] and Path(sorted(glob.glob(str(ROOT / "runs/*E1_rules_only/metrics.json")))[-1]).read_text()))["latency_ms_per_prompt"], 2.63, 2)

# ---------------- 8.3 in-family / LODO / length-only / gap ----------------
t83 = {  # fam: (infam hyb nat, lm), (lodo hyb nat, lm), (lodo len nat, lm), gap ml nat
    "deepset": ((.93, .84), (.60, .60), (.81, .50), .35), "jackhhao": ((.96, .88), (.75, .60), (.86, .50), .27), "spml": ((1.00, .70), (.83, .68), (.99, .62), .18),
    "jbb": ((.56, .44), (.55, .49), (.64, .49), .03), "trustair": ((.74, .64), (.61, .55), (.69, .50), .14)}
for f, (inf, lod, ln, gap) in t83.items():
    for i, s in enumerate(("natural", "length_matched")):
        chk("8.3", f"{f} in-family hybrid AUC {s}", auc_avg(sub("infam", f, s), "hybrid"), inf[i], 2)
        chk("8.3", f"{f} LODO hybrid AUC {s}", auc_avg(sub("lodo", f, s), "hybrid"), lod[i], 2)
        chk("8.3", f"{f} LODO length-only AUC {s}", auc_avg(sub("lodo", f, s), "len_lr"), ln[i], 2)
    a, b = auc_common("infam", "lodo", f, "natural", "ml_only"); chk("8.3", f"{f} in-family minus LODO (ML fusion, natural)", a - b, gap, 2)
for f, c in (("deepset", .25), ("jackhhao", .34), ("trustair", .10), ("spml", .04)):
    a, b = auc_common("infam", "lodo", f, "length_matched", "ml_only"); chk("8.3", f"{f} gap ML fusion length-matched", a - b, c, 2)
for f, c in (("deepset", .48), ("jackhhao", .73), ("spml", .59), ("jbb", .47), ("trustair", .56)):
    chk("8.3", f"{f} LODO-on-length-matched-pool hybrid AUC natural", auc_avg(sub("lodo_lm", f, "natural"), "hybrid"), c, 2)
# F1 in-family length-only and ML-fusion (EXPERIMENTAL_RESULTS)
for f, c in (("spml", 1.00), ("jackhhao", .86), ("deepset", .82)): chk("F1", f"{f} in-family length-only AUC natural", auc_avg(sub("infam", f, "natural"), "len_lr"), c, 2)
for f, c in (("spml", 1.00), ("jackhhao", .96), ("deepset", .93)): chk("F1", f"{f} in-family ML fusion AUC natural", auc_avg(sub("infam", f, "natural"), "ml_only"), c, 2)
for f, c in (("spml", .69), ("jackhhao", .87), ("deepset", .84), ("trustair", .63)): chk("F1", f"{f} in-family ML fusion AUC length-matched", auc_avg(sub("infam", f, "length_matched"), "ml_only"), c, 2)
for f, c in (("deepset", .51), ("jackhhao", .51), ("trustair", .51)): chk("F1", f"{f} in-family length-only AUC length-matched", auc_avg(sub("infam", f, "length_matched"), "len_lr"), c, 2)
# F3 hybrid minus length-only, LODO natural
for f, c in (("deepset", -.22), ("jackhhao", -.11), ("spml", -.16), ("jbb", -.09), ("trustair", -.08)):
    t = sub("lodo", f, "natural"); chk("F3", f"{f} hybrid minus length-only AUC LODO natural", auc_avg(t, "hybrid") - auc_avg(t, "len_lr"), c, 2)
for f, c in (("deepset", .10), ("jackhhao", .10), ("trustair", .05), ("spml", .06), ("jbb", -.005)):
    t = sub("lodo", f, "length_matched"); chk("F3", f"{f} hybrid minus length-only AUC LODO length-matched", auc_avg(t, "hybrid") - auc_avg(t, "len_lr"), c, 3 if f == "jbb" else 2)

# ---------------- fixed-FPR realized ----------------
thr = {j: float(np.quantile(g[g.label == 0].hybrid.values, 0.95, method="higher")) for j, g in V.groupby("job")}
claims_fpr = {"deepset": (.006, .05), "jackhhao": (.095, .45), "spml": (.000, .11), "jbb": (.000, .02), "trustair": (.709, .80)}
for f, (cf, cr) in claims_fpr.items():
    t = sub("lodo", f, "natural").copy(); t["thr"] = t.job.map(thr); t["p"] = (t.hybrid > t.thr).astype(int)
    fr = np.mean([g[g.label == 0].p.mean() for _, g in t.groupby("seed")]); rc = np.mean([g[g.label == 1].p.mean() for _, g in t.groupby("seed")])
    chk("8.3", f"{f} realized FPR at 5% target (hybrid, LODO)", fr, cf, 3); chk("8.3", f"{f} recall at 5% target", rc, cr, 2)

# ---------------- 8.4 paired contrasts (point) ----------------
c84 = {"deepset": ((.053, .088), (.017, .006)), "jackhhao": ((.005, -.118), (.057, .079)), "spml": ((.231, .134), (.014, .023)), "jbb": ((.035, -.039), (.018, .026)), "trustair": ((.012, -.033), (.009, .019))}
for f, (a, b) in c84.items():
    for i, s in enumerate(("natural", "length_matched")):
        t = sub("lodo", f, s)
        chk("8.4", f"{f} hybrid - rules ({s})", auc_avg(t, "hybrid") - auc_avg(t, "rules"), a[i], 3)
        chk("8.4", f"{f} hybrid - ML fusion ({s})", auc_avg(t, "hybrid") - auc_avg(t, "ml_only"), b[i], 3)
for f, c in (("deepset", .021), ("jackhhao", .032), ("trustair", .007), ("spml", -.005)):
    t = sub("lodo", f, "natural"); t = t.assign(no_rf=fuse(t, ["rule", "iso", "xgb"])); chk("8.4", f"{f} hybrid-without-RF minus hybrid AUC (LODO natural)", auc_avg(t, "no_rf") - auc_avg(t, "hybrid"), c, 3)

# ---------------- decisions: shipped cascade (real decision code) ----------------
counts = pd.read_parquet(ROOT / "data/rule_sev_counts.parquet").set_index("id")
cn = lambda ids: [tuple(int(x) for x in counts.loc[i, ["crit", "high", "med", "low", "info"]]) for i in ids]
c_dec = {"deepset": (.21, .006), "jackhhao": (.62, .166), "spml": (.22, .007), "jbb": (.04, .030), "trustair": (.69, .594)}
for f, (cr, cf) in c_dec.items():
    t = sub("lodo", f, "natural").copy(); t["d"] = [qg.decide_counts(c, qg.ml_severity(x)) for c, x in zip(cn(t.id), t.hybrid)]; t["p"] = (t.d != "allow").astype(int)
    chk("8.4/F6", f"{f} rules+ML nonallow recall", np.mean([g[g.label == 1].p.mean() for _, g in t.groupby("seed")]), cr, 2)
    chk("8.4/F6", f"{f} rules+ML nonallow FPR", np.mean([g[g.label == 0].p.mean() for _, g in t.groupby("seed")]), cf, 3)
    if f == "trustair":
        t["rb"] = t.d.isin(["review", "block"]).astype(int)
        chk("F6", "trustair rules+ML review-or-block recall", np.mean([g[g.label == 1].rb.mean() for _, g in t.groupby("seed")]), .32, 2)
        chk("F6", "trustair rules+ML review-or-block FPR", np.mean([g[g.label == 0].rb.mean() for _, g in t.groupby("seed")]), .116, 3)
        r0 = P[(P.family == f)]; chk("F6", "trustair rules-only review-or-block recall", r0[r0.label == 1].pred_review.add(r0[r0.label == 1].pred_block).clip(0, 1).mean(), .24, 2)

# ---------------- special sets (scheme all) ----------------
A = T[T.scheme == "all"]
for fam, hd, h5, rm in (("gandalf", .628, .360, .432), ("notinject", .156, .050, .090), ("dolly", .037, .004, .002)):
    g = A[A.row_family == fam].copy(); gv = V[(V.scheme == "all")]
    t5 = {j: float(np.quantile(x[x.label == 0].hybrid.values, 0.95, method="higher")) for j, x in gv.groupby("job")}
    chk("8.6", f"{fam} hybrid flag rate default 0.5", np.mean([(x.hybrid >= .5).mean() for _, x in g.groupby("seed")]), hd, 3)
    g["t5"] = g.job.map(t5); chk("8.6", f"{fam} hybrid flag rate at 5% threshold", np.mean([(x.hybrid > x.t5).mean() for _, x in g.groupby("seed")]), h5, 3)
    g["d"] = [qg.decide_counts(c, qg.ml_severity(x)) for c, x in zip(cn(g.id), g.hybrid)]; chk("8.6", f"{fam} rules+ML nonallow flag rate", np.mean([(x.d != "allow").mean() for _, x in g.groupby("seed")]), rm, 3)

# ---------------- 8.5 failure injection (score level, floor off) ----------------
lt = T[T.scheme == "lodo"].copy(); lt["t_full"] = lt.job.map(thr)
for f, c in (("jackhhao", .278), ("trustair", .785)):
    t = lt[lt.fam == f]; fr = np.mean([((x.ml_only > x.t_full)[x.label == 0]).mean() for _, x in t.groupby("seed")]); chk("8.5", f"{f} FPR after dropping rule provider (floor off, full-system threshold)", fr, c, 3)
for f, c in (("jackhhao", .095), ("trustair", .709)):
    t = lt[lt.fam == f]; chk("8.5", f"{f} FPR full system", np.mean([((x.hybrid > x.t_full)[x.label == 0]).mean() for _, x in t.groupby("seed")]), c, 3)
t = lt[lt.fam == "jackhhao"]
for drop, cf, cr in (("rf", .027, .41), ("xgb", .039, .38)):
    m = [k for k in ("rule", "iso", "rf", "xgb") if k != drop]; s = fuse(t, m)
    chk("8.5", f"jackhhao FPR dropping {drop}", np.mean([((s[x.index] > x.t_full)[x.label == 0]).mean() for _, x in t.groupby("seed")]), cf, 3)
    chk("8.5", f"jackhhao recall dropping {drop}", np.mean([((s[x.index] > x.t_full)[x.label == 1]).mean() for _, x in t.groupby("seed")]), cr, 2)
SC = pd.read_csv(sorted(glob.glob(str(ROOT / "runs/*E3E6_analysis/scenarios.csv")))[-1])  # floor-on claim is checked against the analysis output (decision code needs service-level inputs)
deg = SC[(SC.floor == "on") & (SC.scenario != "full") & SC.cls.isin(["malicious", "benign"])]
chk("8.5", "min non-allow rate over all degraded scenarios, floor on", float(deg.flag_nonallow.min()), 1.00, 2)
mb = SC[(SC.floor == "on") & (SC.scenario == "model_missing_or_corrupt") & SC.cls.isin(["malicious", "benign"])]
chk("8.5", "min review-or-block rate when model missing, floor on", float(mb.flag_review_block.min()), 1.00, 2)
for f, c in (("jackhhao", .078), ("trustair", .031), ("spml", .004), ("deepset", .000), ("jbb", .000)):
    chk("8.5", f"{f} malicious block share when model missing, floor on", float(mb[(mb.fam == f) & (mb.cls == "malicious")].block.iloc[0]), c, 3)

for sc_, fl_, c_ in (("full", "off", .17), ("drop_rule", "off", .33)):
    r_ = SC[(SC.scenario == sc_) & (SC.floor == fl_) & (SC.fam == "jackhhao") & (SC.cls == "benign")].flag_nonallow.iloc[0]; chk("8.5/abstract", f"jackhhao benign non-allow, {sc_}, floor off (shipped cascade)", float(r_), c_, 2)
# review-driven additions: sign flip when trained on length-matched pools; rule E1 ranges
t = sub("lodo_lm", "deepset", "natural"); chk("8.4", "deepset hybrid - rules, LODO trained on length-matched pools (natural)", auc_avg(t, "hybrid") - auc_avg(t, "rules"), -.062, 3)
for f, c in (("deepset", .54), ("jackhhao", .75), ("spml", .60), ("jbb", .51), ("trustair", .60)):
    d = P[P.family == f]; chk("9", f"E1 rule-score AUC {f} (natural)", roc_auc_score(d.label, d.rule_score), c, 2)

# ---------------- ML never produces review/block without a rule hit ----------------
def ml_alone():
    t = T[T.scheme == "lodo"].copy(); c = np.array(cn(t.id)); norule = (c.sum(1) == 0)
    d = np.array([qg.decide_counts(tuple(x), qg.ml_severity(s)) for x, s in zip(c, t.hybrid)])
    return int(len(t)), int(norule.sum()), int(np.isin(d[norule], ["review", "block"]).sum()), int((np.isin(d[~norule], ["review", "block"]) & np.isin(np.array([qg.decide_counts(tuple(x), None) for x in c[~norule]]), ["allow", "warn"])).sum())
n_rows, n_norule, n_bad, n_lift = ml_alone()
chk("8.4", "LODO test rows", float(n_rows), 32260, 0); chk("8.4", "rows with no rule finding", float(n_norule), 23885, 0)
chk("8.4", "no-rule rows reaching review/block through ML", float(n_bad), 0, 0); chk("8.4", "rule-flagged rows lifted to review/block by ML", float(n_lift), 488, 0)

# ---------------- E7 (recomputed from results.parquet / diagnostics.parquet; CIs are bootstrap-random and not re-derived) ----------------
def e7(s):
    d = sorted(glob.glob(str(ROOT / f"runs/*E7_qkernel_{s}")))[-1]; return pd.read_parquet(d + "/results.parquet"), pd.read_parquet(d + "/diagnostics.parquet")
for s, fam_claims, ang_share, ent in (("infam", {"deepset": -.003, "jackhhao": -.001, "spml": -.000, "jbb": -.056, "trustair": -.000}, .88, (.044, .064, .072)),
                                       ("lodo", {"deepset": .017, "jackhhao": .014, "spml": .003, "jbb": .002, "trustair": -.006}, 1.0, (.087, .117, .092))):
    R7, D7 = e7(s); Rm = R7[~R7.group.isin(["timing", "quantum_shots"])]
    for f, c in fam_claims.items():
        x = Rm[Rm.fam == f]; per_n = []
        for n in (3, 5, 8):
            xx = x[x.n_qubits == n]; q = xx[xx.model == "BEST_QUANTUM"].groupby("seed").outer_auc.mean(); cl = xx[xx.model == "BEST_CLASSICAL"].groupby("seed").outer_auc.mean(); per_n.append((q - cl).values)
        chk("8.7", f"E7 {s} {f} family-level primary difference (quantum - classical)", float(np.mean(per_n, axis=0).mean()), c, 3)
    chk("8.7", f"E7 {s} share of folds where angle kernel is the selected quantum model", float((Rm[Rm.model == "BEST_QUANTUM"].params.str.startswith("angle")).mean()), ang_share, 2)
    M = Rm.groupby(["fam", "n_qubits", "model"]).outer_auc.mean().unstack()
    for k, c in zip(("zz1", "zz2", "proj_zz2"), ent): chk("8.7", f"E7 {s} {k} minus RBF-SVM (mean deficit)", float((M["RBF-SVM"] - M[k]).mean()), c, 3)
    chk("8.7", f"E7 {s} entangling kernels below RBF-SVM in all 15 cells", float(((M[["zz1", "zz2", "proj_zz2"]].sub(M["RBF-SVM"], axis=0)) < 0).all().all()), 1.0, 0)
    if s == "infam":
        chk("8.7", "E7 infam cells with CI-free sign: best-quantum mean below best-classical in >= 8 of 15 cells", float(((M.BEST_QUANTUM - M.BEST_CLASSICAL) < 0).sum() >= 8), 1.0, 0)
        chk("8.7", "E7 infam angle minus RBF-SVM mean", float((M.angle - M["RBF-SVM"]).mean()), -.0002, 4)
        g = D7[D7.kernel == "angle"].geo_diff_vs_rbf; chk("8.7", "E7 infam angle geometric difference max", float(g.max()), 8.9, 1)
        for k, n_, c in (("zz1", 3, .189), ("zz2", 3, .198), ("zz1", 8, .006), ("zz2", 8, .006)): chk("8.7", f"E7 infam {k} offdiag mean n={n_}", float(D7[(D7.kernel == k) & (D7.n_qubits == n_)].offdiag_mean.mean()), c, 3)
        sh = Rm  # shot-noise rows are in R7
        for k, shots, c in (("angle", 128, .691), ("angle", 1024, .730), ("zz2", 128, .763), ("zz2", 1024, .774)):
            z = R7[(R7.model == k + "_shots") & (R7.shots == shots) & (R7.n_qubits == 5)]; chk("8.7", f"E7 shot noise {k} {shots} shots AUC", float(z.outer_auc.mean()), c, 3)
    else:
        chk("8.7", "E7 lodo selected classical AUC (mean over fam,n)", float(M.BEST_CLASSICAL.mean()), .772, 3); chk("8.7", "E7 lodo fixed RBF-SVM AUC (mean over fam,n)", float(M["RBF-SVM"].mean()), .781, 3)
        chk("8.7", "E7 lodo angle minus RBF-SVM mean", float((M.angle - M["RBF-SVM"]).mean()), -.002, 3); chk("8.7", "E7 lodo cells angle > RBF-SVM", float(((M.angle - M["RBF-SVM"]) > 0).sum()), 7, 0)
        g = D7[D7.kernel == "angle"].geo_diff_vs_rbf; chk("8.7", "E7 lodo angle geometric difference min", float(g.min()), 1.1, 1); chk("8.7", "E7 lodo angle geometric difference max", float(g.max()), 2.8, 1)
        chk("8.7", "E7 lodo angle geometric difference median", float(g.median()), 1.6, 1); chk("8.7", "E7 lodo sqrt(N)", float(D7.sqrt_N.mean()), 37.9, 1)
        ge = D7[D7.kernel != "angle"].geo_diff_vs_rbf; chk("8.7", "E7 lodo entangling per-fold geometric difference min", float(D7[D7.kernel != "angle"].geo_diff_vs_rbf.min()), 46.2, 1); chk("8.7", "E7 lodo entangling per-fold geometric difference max", float(D7[D7.kernel != "angle"].geo_diff_vs_rbf.max()), 263.4, 1)

# ---------------- report ----------------
bad = [r for r in rows if r[4] == "MISMATCH"]; r1 = [r for r in rows if r[4] == "ROUND1"]
out = ["# NUMBERS_AUDIT", "", "Generated by `framework/audit_numbers.py` (independent recomputation from `runs/*/scores.parquet`, `predictions.parquet`, `benchmark_v1.parquet`; the analysis CSVs are not used except where noted).",
       f"Claims checked: **{len(rows)}** · OK: **{sum(r[4] == 'OK' for r in rows)}** · ROUND1 (off by one unit in the last printed digit): **{len(r1)}** · MISMATCH: **{len(bad)}**", "",
       "Not covered here (CIs from the 1,000/200-resample bootstraps, per-seed SDs, Tables 1–15 CI columns): they are random-number dependent and are traceable only to `results_long.csv`/`paired_contrasts.csv`.", "",
       "| section | claim | text says | recomputed | status |", "|---|---|---|---|---|"] + [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in sorted(rows, key=lambda r: {"MISMATCH": 0, "ROUND1": 1, "OK": 2}[r[4]])]
(ROOT / "research/NUMBERS_AUDIT.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"claims={len(rows)} ok={sum(r[4]=='OK' for r in rows)} round1={len(r1)} mismatch={len(bad)}")
for r in bad + r1: print(r)
sys.exit(1 if bad else 0)
