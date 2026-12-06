import hashlib, glob
from common import *
PH7 = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training")
mean, scl = ev.scaler.mean_, ev.scaler.scale_
seen = {}
for d in sorted(glob.glob(str(PH7 / "run-*"))):
    f = Path(d) / "splits" / "train.jsonl"
    if not f.exists(): continue
    h = hashlib.sha256(f.read_bytes()).hexdigest()[:12]
    seen.setdefault(h, []).append(Path(d).name)
print("distinct train.jsonl contents:", {h: (len(v), v[0]) for h, v in seen.items()})
res = []
for h, runs in seen.items():
    f = PH7 / runs[0] / "splits" / "train.jsonl"
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    X = ev.feature_matrix([r["text"] for r in rows])
    m, s = X.mean(axis=0), X.std(axis=0)
    dm = np.abs(m - mean); ds_ = np.abs(s - scl)
    y = np.array([int(r["label"]) for r in rows])
    res.append((h, runs[0], len(rows), int(y.sum()), float(dm.max()), float(ds_.max()), float(np.abs(m[:5]-mean[:5]).max())))
    print(h, runs[0], "n", len(rows), "malicious", int(y.sum()), "| max|mean diff|", round(float(dm.max()), 6), "max|std diff|", round(float(ds_.max()), 6), "| length mean/std in this split:", round(float(m[0]),2), round(float(s[0]),2))
