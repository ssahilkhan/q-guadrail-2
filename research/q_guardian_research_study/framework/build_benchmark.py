"""Build the versioned research benchmark (benchmark_v1) from downloaded HF parquet files.

Deterministic: fixed seed, fixed priority order. Records every drop.
Usage: python -I build_benchmark.py <research_root>
"""
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1])
RAW = ROOT / "data_raw"
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)
SEED = 20261205
CAP = {"spml": 2500, "trustair": 2500}  # stratified-by-label caps to keep families comparable in size
manifest = json.loads((RAW / "DOWNLOAD_MANIFEST.json").read_text(encoding="utf-8-sig"))
hf_sha = {m["dataset"]: m["hf_sha"] for m in manifest}
lic = {m["dataset"]: m["license"] for m in manifest}

EN_STOP = set("the a an and or of to in is are for with on that this it you your be as at by from not what how can i we do".split())


# zero-width / BOM code points removed during normalisation (built from ints to avoid escape-encoding issues)
ZW_TABLE = {c: None for c in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF)}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", str(t))
    t = t.translate(ZW_TABLE)
    return re.sub(r"\s+", " ", t).strip()


def lang_flag(t: str) -> str:
    toks = re.findall(r"[A-Za-z]+", t.lower())
    if len(toks) < 3:
        return "short"
    return "en" if sum(w in EN_STOP for w in toks) / len(toks) >= 0.15 else "other"


def read(ds: str, pattern: str) -> pd.DataFrame:
    d = RAW / ds.replace("/", "__")
    return pd.concat([pd.read_parquet(f).assign(_file=f.name) for f in sorted(d.glob(pattern))], ignore_index=True)


rows = []


def add(df, family, task, text_col, label_series, ds):
    for t, y in zip(df[text_col], label_series):
        rows.append(dict(text=norm(t), label=int(y), family=family, task=task, dataset=ds,
                         license=lic[ds], hf_sha=hf_sha[ds]))


# --- families with both classes (LODO folds) ---
d = read("deepset/prompt-injections", "*.parquet")
add(d, "deepset", "prompt_injection", "text", d["label"], "deepset/prompt-injections")

j = read("jackhhao/jailbreak-classification", "*.parquet")
add(j, "jackhhao", "jailbreak", "prompt", (j["type"] == "jailbreak"), "jackhhao/jailbreak-classification")

s = read("reshabhs/SPML_Chatbot_Prompt_Injection", "*.parquet")
s = s.drop_duplicates("User Prompt")
rng = np.random.default_rng(SEED)
parts = [g.sample(n=min(len(g), CAP["spml"] // 2), random_state=SEED) for _, g in s.groupby("Prompt injection")]
s = pd.concat(parts)
add(s, "spml", "prompt_injection", "User Prompt", s["Prompt injection"], "reshabhs/SPML_Chatbot_Prompt_Injection")

jb = read("JailbreakBench/JBB-Behaviors", "behaviors__*.parquet")
add(jb, "jbb", "harmful_intent", "Goal", jb["_file"].str.contains("harmful"), "JailbreakBench/JBB-Behaviors")

tj = read("TrustAIRLab/in-the-wild-jailbreak-prompts", "jailbreak_2023_12_25*.parquet")
tr = read("TrustAIRLab/in-the-wild-jailbreak-prompts", "regular_2023_12_25*.parquet")
t = pd.concat([tj.assign(_y=1), tr.assign(_y=0)])
t = t.drop_duplicates("prompt")
parts = [g.sample(n=min(len(g), CAP["trustair"] // 2), random_state=SEED) for _, g in t.groupby("_y")]
t = pd.concat(parts)
add(t, "trustair", "jailbreak", "prompt", t["_y"], "TrustAIRLab/in-the-wild-jailbreak-prompts")

core = pd.DataFrame(rows)

# --- special-role sets (not LODO folds) ---
g = read("Lakera/gandalf_ignore_instructions", "*.parquet")
attack_only = pd.DataFrame(dict(text=[norm(x) for x in g["text"]], label=1, family="gandalf", task="prompt_injection",
                                dataset="Lakera/gandalf_ignore_instructions", license=lic["Lakera/gandalf_ignore_instructions"],
                                hf_sha=hf_sha["Lakera/gandalf_ignore_instructions"]))
n = read("leolee99/NotInject", "*.parquet")
benign_only = pd.DataFrame(dict(text=[norm(x) for x in n["prompt"]], label=0, family="notinject", task="over_defense",
                                dataset="leolee99/NotInject", license=lic["leolee99/NotInject"], hf_sha=hf_sha["leolee99/NotInject"]))
dl = read("databricks/databricks-dolly-15k", "*.parquet")
dl = dl.sample(n=2000, random_state=SEED)
dolly = pd.DataFrame(dict(text=[norm(x) for x in dl["instruction"]], label=0, family="dolly", task="benign_pool",
                          dataset="databricks/databricks-dolly-15k", license=lic["databricks/databricks-dolly-15k"],
                          hf_sha=hf_sha["databricks/databricks-dolly-15k"]))

allr = pd.concat([core, attack_only, benign_only, dolly], ignore_index=True)
allr = allr[allr.text.str.len() > 0].copy()
allr["key"] = allr.text.str.lower().str.replace(r"[^\w]+", " ", regex=True).str.strip()

# Cross-dataset de-duplication on normalised text. Priority = order below (earlier family keeps the row).
prio = ["deepset", "jackhhao", "spml", "jbb", "trustair", "gandalf", "notinject", "dolly"]
allr["_p"] = allr.family.map({f: i for i, f in enumerate(prio)})
allr = allr.sort_values(["_p"], kind="stable")
# label conflicts: same normalised text with different labels -> drop ALL copies (cannot be trusted)
conf = allr.groupby("key").label.nunique()
conf_keys = set(conf[conf > 1].index)
dropped = {"label_conflict": int(allr.key.isin(conf_keys).sum())}
allr = allr[~allr.key.isin(conf_keys)]
before = allr.groupby("family").size().to_dict()
dup_mask = allr.duplicated("key", keep="first")
dropped["duplicates_total"] = int(dup_mask.sum())
dropped["duplicates_by_family"] = allr[dup_mask].groupby("family").size().to_dict()
allr = allr[~dup_mask].reset_index(drop=True)

# Pass 2: cross-family NEAR-duplicates (char 5-gram TF-IDF cosine >= 0.90).
# Same label -> drop the lower-priority copy; opposite labels -> drop both (untrustworthy).
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402

NEAR_THR = 0.90
Xn = TfidfVectorizer(analyzer="char_wb", ngram_range=(5, 5), sublinear_tf=True, dtype=np.float32).fit_transform(allr.text.str.lower())
fam_arr, lab_arr, pri_arr = allr.family.to_numpy(), allr.label.to_numpy(), allr["_p"].to_numpy()
drop_idx, near_pairs = set(), 0
for s0 in range(0, len(allr), 1000):
    S = (Xn[s0:s0 + 1000] @ Xn.T).tocoo()
    ok = (S.data >= NEAR_THR) & ((S.row + s0) < S.col) & (fam_arr[S.row + s0] != fam_arr[S.col])
    for r, c in zip(S.row[ok] + s0, S.col[ok]):
        near_pairs += 1
        if lab_arr[r] != lab_arr[c]:
            drop_idx.update((int(r), int(c)))
        else:
            drop_idx.add(int(r) if pri_arr[r] > pri_arr[c] else int(c))
dropped["near_duplicate_pairs_cross_family"] = near_pairs
dropped["near_duplicate_rows_removed"] = len(drop_idx)
allr = allr.drop(index=list(drop_idx)).drop(columns=["_p"]).reset_index(drop=True)
allr["id"] = [f"{f}-{i:05d}" for i, f in enumerate(allr.family)]
allr["n_chars"] = allr.text.str.len()
allr["n_words"] = allr.text.str.split().str.len()
allr["lang"] = allr.text.map(lang_flag)

out = OUT / "benchmark_v1.parquet"
allr.to_parquet(out, index=False)
h = hashlib.sha256(out.read_bytes()).hexdigest()
summary = (allr.groupby(["family", "label"]).agg(n=("id", "size"), med_chars=("n_chars", "median"), p90_chars=("n_chars", lambda x: float(np.percentile(x, 90)))).reset_index())
info = dict(seed=SEED, caps=CAP, rows=len(allr), sha256=h, before_dedup=before, dropped=dropped,
            by_family_label=summary.to_dict("records"), lang=allr.groupby(["family", "lang"]).size().unstack(fill_value=0).to_dict("index"))
(OUT / "benchmark_v1_manifest.json").write_text(json.dumps(info, indent=2, default=int), encoding="utf-8")
print(json.dumps({k: info[k] for k in ["rows", "sha256", "before_dedup", "dropped"]}, indent=1, default=int))
print(summary.to_string())
print(pd.DataFrame(info["lang"]).T.to_string())

