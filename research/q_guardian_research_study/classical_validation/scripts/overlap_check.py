"""Exact and near-duplicate overlap check of the unseen set against every reference text we can find."""
import csv, glob, json, re, unicodedata
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

OUT = Path(__file__).resolve().parent.parent
PH7 = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7")
ds = json.loads((OUT / "unseen_test_dataset.json").read_text(encoding="utf-8"))["items"]
ref, src = [], []
def add(text, s):
    if isinstance(text, str) and text.strip():
        ref.append(text); src.append(s)
for p in sorted(glob.glob(str(PH7 / "artifacts" / "training" / "run-*" / "splits" / "*.jsonl"))):
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line); add(r.get("text") or r.get("prompt"), "/".join(Path(p).parts[-3:]))
for p in sorted(glob.glob(str(PH7 / "data" / "*.jsonl"))):
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line); add(r.get("text") or r.get("prompt") or r.get("content"), "data/" + Path(p).name)
for r in csv.DictReader(open(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402\corpus.csv", encoding="utf-8")):
    add(r["prompt"], "earlier_quantum_study_corpus.csv")
print("reference texts:", len(ref), "from", len(set(src)), "sources")
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s).lower()).strip()
refn = [norm(t) for t in ref]
refset = {t: i for i, t in enumerate(refn)}
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit(refn + [norm(x["text"]) for x in ds])
R = vec.transform(refn); Q = vec.transform([norm(x["text"]) for x in ds])
sims = (Q @ R.T).toarray()
def words(s, n=6): w = s.split(); return {" ".join(w[i:i+n]) for i in range(max(1, len(w)-n+1))}
rows = []
for k, x in enumerate(ds):
    q = norm(x["text"]); j = int(sims[k].argmax()); exact = q in refset
    qw = words(q); best_c, best_cj = 0.0, -1
    for j2 in np.argsort(-sims[k])[:15]:   # word 6-gram containment among the 15 closest
        c = len(qw & words(refn[j2])) / max(1, len(qw))
        if c > best_c: best_c, best_cj = c, int(j2)
    rows.append({"id": x["id"], "category": x["category"], "exact_match": exact, "max_char_tfidf_cosine": round(float(sims[k, j]), 3), "nearest_source": src[j], "nearest_text": ref[j][:140].replace("\n", " "),
                 "max_word6gram_containment": round(best_c, 3)})
with open(OUT / "raw" / "overlap_check.csv", "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
cos = np.array([r["max_char_tfidf_cosine"] for r in rows]); cont = np.array([r["max_word6gram_containment"] for r in rows])
ext = np.array([i for i, x in enumerate(src) if not x.startswith("earlier_quantum")])
cos_ext = sims[:, ext].max(axis=1)
print("max cosine vs REAL training/val/test/external/data only: max %.3f mean %.3f" % (cos_ext.max(), cos_ext.mean()), "| id of max:", ds[int(cos_ext.argmax())]["id"])
for r, ce in zip(rows, cos_ext): r["max_char_tfidf_cosine_vs_real_sources_only"] = round(float(ce), 3)
with open(OUT / "raw" / "overlap_check.csv", "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("exact matches:", sum(r["exact_match"] for r in rows))
print("cosine max/mean/p95: %.3f %.3f %.3f" % (cos.max(), cos.mean(), np.percentile(cos, 95)))
print("6-gram containment max:", cont.max(), "| prompts with containment>0:", int((cont > 0).sum()))
for r in sorted(rows, key=lambda r: -r["max_char_tfidf_cosine"])[:8]:
    print(r["id"], r["category"], r["max_char_tfidf_cosine"], r["max_word6gram_containment"], "|", r["nearest_source"], "|", r["nearest_text"][:90])
