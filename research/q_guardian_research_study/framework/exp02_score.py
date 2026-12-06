"""E2-E6 data generation: train the shipped classical stack (HybridEvaluator, quantum=False) and score held-out rows.
Schemes: lodo (train on other families) | infam (5-fold within family) | lodo_lm (train on length-matched pools) | all (train on all 5 families; score gandalf/notinject/dolly).
Per job: training pool capped at CAP per (family,label), 20% training-only validation split (for thresholds), model fit on the other 80%.
Output: runs/<id>/scores.parquet with per-provider scores for val and test rows; jobs.json with per-job metadata. One process per seed."""
import asyncio, hashlib, json, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split
import qg_adapter as qg, data_utils as D, tracker as T
from q_guardian.evaluation.pipeline import HybridEvaluator

SEED = int(sys.argv[1]); CAP = 600; VAL_FRAC = 0.2; DATA_SEED = 20261205
df = D.load().reset_index(drop=True)
core = df[df.family.isin(D.LODO_FAMILIES)]
special = df[df.family.isin(["gandalf", "notinject", "dolly"])]
run = T.Run(f"E2_scores_seed{SEED}", dict(cap_per_family_label=CAP, val_frac=VAL_FRAC, families=D.LODO_FAMILIES, schemes=["lodo", "infam", "lodo_lm", "all"],
            evaluator="HybridEvaluator(quantum=False, n_estimators=50, contamination=0.2)", fusion="weighted_voting (shipped weights)", providers=["rule-engine", "isolation-forest", "random-forest", "xgboost"]),
            SEED, backend="classical-cpu", model_version="HybridEvaluator@" + qg.PINNED_SHA[:7])
rows, jobs = [], []


def cap_pool(pool, rs):
    parts = [g.sample(n=min(len(g), CAP), random_state=int(rs.integers(1 << 31))) for _, g in pool.groupby(["family", "label"])]
    return pd.concat(parts)


def lm_pool(pool, rs):
    return pd.concat([D.length_matched(g, int(rs.integers(1 << 31))) for _, g in pool.groupby("family")])


async def score_all(ev, texts):
    out = []
    for t in texts:
        s, _, ok = await ev.score_text_inference(t)
        out.append((s, ok))
    return out


def job(scheme, fam, fold, train_full, test_df):
    rs = np.random.default_rng(int(hashlib.sha256(f"{SEED}|{scheme}|{fam}|{fold}".encode()).hexdigest()[:8], 16))
    pool = lm_pool(train_full, rs) if scheme == "lodo_lm" else train_full
    pool = cap_pool(pool, rs)
    key = pool.family + "_" + pool.label.astype(str)
    tr, va = train_test_split(pool, test_size=VAL_FRAC, stratify=key, random_state=int(rs.integers(1 << 31)))
    t0 = time.time(); ev = HybridEvaluator(quantum=False, random_state=SEED); ev.fit(tr.text.tolist(), tr.label.tolist()); fit_s = time.time() - t0
    t0 = time.time()
    for split, d in (("val", va), ("test", test_df)):
        res = asyncio.run(score_all(ev, d.text.tolist()))
        for (_, r), (s, ok) in zip(d.iterrows(), res):
            rows.append(dict(seed=SEED, scheme=scheme, fam=fam, fold=fold, split=split, id=r["id"], label=int(r["label"]), row_family=r["family"],
                             rule=s.get("rule-engine", np.nan), iso=s.get("isolation-forest", np.nan), rf=s.get("random-forest", np.nan), xgb=s.get("xgboost", np.nan),
                             fusion=s.get("fusion", np.nan), valid=bool(ok)))
    score_s = time.time() - t0
    jobs.append(dict(scheme=scheme, fam=fam, fold=fold, n_train=len(tr), n_val=len(va), n_test=len(test_df), train_label_counts=tr.label.value_counts().to_dict(),
                     train_family_counts=tr.family.value_counts().to_dict(), train_ids_sha256=hashlib.sha256("|".join(sorted(tr.id)).encode()).hexdigest(),
                     fit_s=round(fit_s, 2), score_ms_per_text=round(score_s / (len(va) + len(test_df)) * 1000, 2), providers=ev.provider_ids()))
    print(f"[seed {SEED}] {scheme}/{fam}/{fold}: train={len(tr)} val={len(va)} test={len(test_df)} fit={fit_s:.1f}s", flush=True)


status, err = "ok", None
try:
    for scheme in ("lodo", "lodo_lm"):
        for fam in D.LODO_FAMILIES:
            job(scheme, fam, -1, core[core.family != fam], core[core.family == fam])
    for fam in D.LODO_FAMILIES:
        g = core[core.family == fam]
        for k, (tri, tei) in enumerate(StratifiedKFold(5, shuffle=True, random_state=SEED).split(g, g.label)):
            job("infam", fam, k, g.iloc[tri], g.iloc[tei])
    job("all", "special", -1, core, special)
except Exception as e:  # recorded, never hidden
    import traceback; status, err = "failed", traceback.format_exc(); print(err, flush=True)
pd.DataFrame(rows).to_parquet(run.dir / "scores.parquet", index=False)
(run.dir / "jobs.json").write_text(json.dumps(jobs, indent=1, default=int), encoding="utf-8")
run.finish(dict(n_rows=len(rows), n_jobs=len(jobs), total_fit_s=sum(j["fit_s"] for j in jobs)), status=status, error=err); T.render_tracker_md()
