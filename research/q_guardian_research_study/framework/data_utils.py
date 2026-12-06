import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
LODO_FAMILIES = ["deepset", "jackhhao", "spml", "jbb", "trustair"]


def load():
    return pd.read_parquet(ROOT / "data" / "benchmark_v1.parquet")


def length_matched(df, seed, n_bins=10):
    """Within one family: bin log(n_chars) into quantile bins over the pooled data, then subsample both classes to equal counts per bin.
    Removes the length shortcut by construction (class-conditional length distributions match at bin resolution)."""
    d = df.copy(); d["_lb"] = pd.qcut(np.log1p(d.n_chars), q=n_bins, duplicates="drop", labels=False)
    rng = np.random.default_rng(seed); keep = []
    for _, g in d.groupby("_lb"):
        p, n = g[g.label == 1], g[g.label == 0]; k = min(len(p), len(n))
        if k == 0: continue
        keep += list(p.sample(k, random_state=int(rng.integers(1 << 31))).index) + list(n.sample(k, random_state=int(rng.integers(1 << 31))).index)
    return d.loc[keep].drop(columns="_lb")
