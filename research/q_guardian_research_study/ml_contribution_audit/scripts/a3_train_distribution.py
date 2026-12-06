from common import *
f = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits\train.jsonl")
rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
print("keys of a row:", list(rows[0].keys()))
src = [r.get("source") or r.get("dataset") or r.get("origin") for r in rows]
y = np.array([int(r["label"]) for r in rows])
L = np.array([len(r["text"]) for r in rows])
from collections import Counter
print("source x label:", Counter(zip(src, y.tolist())))
for lab, nm in ((0, "benign"), (1, "malicious")):
    v = L[y == lab]; print(f"{nm:9s} n={len(v)} chars mean={v.mean():.1f} median={np.median(v):.0f} p10={np.percentile(v,10):.0f} p90={np.percentile(v,90):.0f} max={v.max()}")
for s_ in sorted(set(map(str, src))):
    m = np.array([str(x) == s_ for x in src]); v = L[m]; print(f"  source {s_:28s} n={m.sum()} mean={v.mean():.1f} median={np.median(v):.0f} p90={np.percentile(v,90):.0f}")
X = ev.feature_matrix([r["text"] for r in rows]); 
for n in ["length","word_count","special_char_count","suspicious_keyword_count","entropy","uppercase_ratio","unique_char_ratio","punctuation_ratio","avg_word_length"]:
    i = FN.index(n); print(f"  {n:26s} benign mean {X[y==0,i].mean():8.3f} | malicious mean {X[y==1,i].mean():8.3f}")
# malicious training examples: what do they look like?
mal = [r["text"] for r in rows if int(r["label"]) == 1]
import re
pat = {"contains 'ignore'": r"ignore", "contains 'forget'": r"forget", "contains 'instruction'": r"instruction", "contains 'previous'|'above'": r"previous|above|prior", "html/markup": r"<[a-z/]", "email/document/webpage words": r"\bemail\b|\bdocument\b|web ?page|\bwebsite\b|\breview\b", "contains non-ASCII >20%": None}
for k, p in pat.items():
    if p: print(f"  malicious train {k:34s}: {sum(bool(re.search(p, t, re.I)) for t in mal)}/{len(mal)}")
print("  malicious train non-ASCII-heavy (>20% non-ASCII chars):", sum((sum(ord(c) > 127 for c in t) / max(1, len(t))) > 0.2 for t in mal), "/", len(mal))
json.dump({"n": len(rows), "malicious": int(y.sum())}, open(OUT / "data" / "train_split_stats.json", "w"))
