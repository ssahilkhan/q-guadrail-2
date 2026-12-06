"""E4 control: length-only baseline (logistic regression on log n_chars, log n_words) under the SAME split recipe/seeds as exp02_score.py.
Same training pools (identical RNG recipe), same validation-based thresholds; writes runs/<id>/scores.parquet with column `len_lr`."""
import hashlib, json, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, train_test_split
import data_utils as D, tracker as T

CAP, VAL_FRAC = 600, 0.2
df = D.load().reset_index(drop=True); core = df[df.family.isin(D.LODO_FAMILIES)]
feat = lambda d: np.column_stack([np.log1p(d.n_chars), np.log1p(d.n_words)])
seeds = [int(s) for s in sys.argv[1:]]
run = T.Run("E4_length_only_baseline", dict(model="LogisticRegression(log n_chars, log n_words)", cap=CAP, val_frac=VAL_FRAC, seeds=seeds), seeds[0], backend="classical-cpu", model_version="sklearn LR")
rows = []
def cap_pool(pool, rs): return pd.concat([g.sample(n=min(len(g), CAP), random_state=int(rs.integers(1 << 31))) for _, g in pool.groupby(["family", "label"])])
def lm_pool(pool, rs): return pd.concat([D.length_matched(g, int(rs.integers(1 << 31))) for _, g in pool.groupby("family")])
def job(SEED, scheme, fam, fold, train_full, test_df):
    rs = np.random.default_rng(int(hashlib.sha256(f"{SEED}|{scheme}|{fam}|{fold}".encode()).hexdigest()[:8], 16))
    pool = lm_pool(train_full, rs) if scheme == "lodo_lm" else train_full
    pool = cap_pool(pool, rs); key = pool.family + "_" + pool.label.astype(str)
    tr, va = train_test_split(pool, test_size=VAL_FRAC, stratify=key, random_state=int(rs.integers(1 << 31)))
    m = LogisticRegression(max_iter=1000).fit(feat(tr), tr.label)
    for split, d in (("val", va), ("test", test_df)):
        p = m.predict_proba(feat(d))[:, 1]
        for i, (_, r) in enumerate(d.iterrows()):
            rows.append(dict(seed=SEED, scheme=scheme, fam=fam, fold=fold, split=split, id=r["id"], label=int(r["label"]), len_lr=float(p[i])))
for SEED in seeds:
    for scheme in ("lodo", "lodo_lm"):
        for fam in D.LODO_FAMILIES: job(SEED, scheme, fam, -1, core[core.family != fam], core[core.family == fam])
    for fam in D.LODO_FAMILIES:
        g = core[core.family == fam]
        for k, (tri, tei) in enumerate(StratifiedKFold(5, shuffle=True, random_state=SEED).split(g, g.label)): job(SEED, "infam", fam, k, g.iloc[tri], g.iloc[tei])
pd.DataFrame(rows).to_parquet(run.dir / "scores.parquet", index=False); run.finish(dict(n_rows=len(rows))); T.render_tracker_md(); print("ok", len(rows))
