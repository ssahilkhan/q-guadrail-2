"""Paired AUC contrasts between layers (E5/E6 attribution), from tracked E2/E4 score files. No training. Row-level paired bootstrap, per-seed AUC averaged over seeds.
Contrasts are decided in advance by the layer-attribution question: what does each layer add over the others, and is length alone as good?"""
import glob, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from scipy.stats import rankdata
import data_utils as D, tracker as T

ROOT = Path(__file__).resolve().parents[1]; DATA_SEED = 20261205; B = 400
W = dict(rule=0.15, iso=0.10, rf=0.35, xgb=0.25)
VAR = {"rules": ["rule"], "ml_only": ["iso", "rf", "xgb"], "hybrid": ["rule", "iso", "rf", "xgb"], "hyb_no_rf": ["rule", "iso", "xgb"], "hyb_no_xgb": ["rule", "iso", "rf"], "hyb_no_iso": ["rule", "rf", "xgb"]}
CONTRASTS = [("hybrid", "rules"), ("hybrid", "ml_only"), ("hybrid", "hyb_no_rf"), ("hybrid", "hyb_no_xgb"), ("hybrid", "hyb_no_iso"), ("hybrid", "len_lr"), ("ml_only", "len_lr"), ("rules", "len_lr")]
run = T.Run("E5_paired_layer_contrasts", dict(contrasts=CONTRASTS, bootstrap=B, schemes=["lodo", "lodo_lm", "infam"]), DATA_SEED, backend="none (analysis)", model_version="n/a")

S = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(ROOT / "runs" / "*E2_scores_seed*" / "scores.parquet")))], ignore_index=True)
S = S[(S.split == "test") & (S.scheme != "all")].copy()
for v, m in VAR.items():
    S[v] = sum(W[k] * S[k] for k in m) / sum(W[k] for k in m)
L = pd.read_parquet(sorted(glob.glob(str(ROOT / "runs" / "*E4_length_only_baseline" / "scores.parquet")))[-1])[["seed", "scheme", "fam", "fold", "split", "id", "len_lr"]]
n0 = len(S); S = S.merge(L, on=["seed", "scheme", "fam", "fold", "split", "id"], how="left"); assert len(S) == n0 and not S.len_lr.isna().any()
core = D.load(); core = core[core.family.isin(D.LODO_FAMILIES)]
lm_ids = {f: set(D.length_matched(core[core.family == f], DATA_SEED).id) for f in D.LODO_FAMILIES}
rng = np.random.default_rng(DATA_SEED)


def auc(y, s):
    r = rankdata(s); n1 = y.sum(); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


rows = []
for scheme in ("lodo", "lodo_lm", "infam"):
    for fam in D.LODO_FAMILIES:
        tf = S[(S.scheme == scheme) & (S.fam == fam)]
        for subset in ("natural", "length_matched"):
            t = tf if subset == "natural" else tf[tf.id.isin(lm_ids[fam])]
            P = {v: t.pivot(index="id", columns="seed", values=v).sort_index() for v in list(VAR) + ["len_lr"]}
            y = t.pivot(index="id", columns="seed", values="label").sort_index().iloc[:, 0].values.astype(int); n = len(y)
            idxs = [rng.integers(0, n, n) for _ in range(B)]
            for a, b in CONTRASTS:
                A, Bm = P[a].values.T, P[b].values.T
                f = lambda ix: np.mean([auc(y[ix], A[s][ix]) - auc(y[ix], Bm[s][ix]) for s in range(A.shape[0])])
                d = f(np.arange(n)); bs = np.array([f(ix) for ix in idxs])
                rows.append(dict(scheme=scheme, fam=fam, subset=subset, a=a, b=b, n=n, auc_a=float(np.mean([auc(y, A[s]) for s in range(A.shape[0])])), auc_b=float(np.mean([auc(y, Bm[s]) for s in range(Bm.shape[0])])),
                                 diff=float(d), lo=float(np.percentile(bs, 2.5)), hi=float(np.percentile(bs, 97.5))))
R = pd.DataFrame(rows); R.to_csv(run.dir / "paired_contrasts.csv", index=False)
run.finish(dict(n_rows=len(R))); T.render_tracker_md(); print("done", len(R))
