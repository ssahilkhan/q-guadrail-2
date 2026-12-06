"""E1: rule-only baseline (the shipped RuleEngine + SecurityDecisionEngine, untuned, untrained). Evaluated on every family, natural and length-matched."""
import json, sys, time, warnings
warnings.filterwarnings('ignore', category=RuntimeWarning)
import pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import qg_adapter as qg, metrics as M, data_utils as D, tracker as T
SEED = 20261205
run = T.Run("E1_rules_only", dict(rules=qg.n_rules(), decision_conventions=["!=allow", ">=review", "block"], length_matched_bins=10), SEED, backend="none (deterministic rules)", model_version="RuleEngine@" + qg.PINNED_SHA[:7])
df = D.load(); t0 = time.time()
res = pd.DataFrame([qg.rule_scan(t) for t in df.text]); df = pd.concat([df.reset_index(drop=True), res], axis=1)
lat = (time.time() - t0) / len(df) * 1000
df["pred_nonallow"] = (df.decision != "allow").astype(int); df["pred_review"] = df.decision.isin(["review", "block"]).astype(int); df["pred_block"] = (df.decision == "block").astype(int)
df.drop(columns=["text"]).to_parquet(run.dir / "predictions.parquet", index=False)
out = {"latency_ms_per_prompt": lat, "rules": qg.n_rules(), "families": {}}
for fam in D.LODO_FAMILIES:
    g = df[df.family == fam]; gl = D.length_matched(g, SEED)
    for tag, x in (("natural", g), ("length_matched", gl)):
        out["families"][f"{fam}/{tag}"] = {c: M.with_ci(x.label, x[p], x.rule_score, B=1000, seed=SEED) for c, p in (("nonallow", "pred_nonallow"), ("review_or_block", "pred_review"), ("block_only", "pred_block"))}
        out["families"][f"{fam}/{tag}"]["n_malicious"] = int(x.label.sum()); out["families"][f"{fam}/{tag}"]["n_benign"] = int((1 - x.label).sum())
for fam in ("gandalf", "notinject", "dolly"):
    g = df[df.family == fam]; out["families"][fam] = dict(n=len(g), flagged_nonallow=float(g.pred_nonallow.mean()), flagged_review_or_block=float(g.pred_review.mean()), flagged_block=float(g.pred_block.mean()))
rc = {}
for fam, g in df.groupby("family"):
    ids = [r for x in g.rule_ids if x for r in x.split(",")]
    rc[fam] = dict(pd.Series(ids, dtype=object).value_counts().head(8)) if ids else {}
(run.dir / "rule_ids_by_family.json").write_text(json.dumps(rc, indent=1, default=int))
run.finish(out); T.render_tracker_md()
for k, v in out["families"].items():
    if "nonallow" in v: a = v["nonallow"]; print(f"{k:24s} n={a['n']:5d} recall={a['recall']:.3f} fpr={a['fpr']:.3f} f1={a['f1']:.3f} bAcc={a['balanced_accuracy']:.3f} AUC={a.get('roc_auc',float('nan')):.3f}")
    else: print(f"{k:24s}", v)
print("latency ms/prompt", round(lat, 2))
