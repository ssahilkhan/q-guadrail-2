import asyncio, csv, json, os, sys
from pathlib import Path
import numpy as np
SP = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad")
SNAP = Path((SP / "cv_snap.txt").read_text().strip())
OUT = Path((SP / "audit_dir.txt").read_text().strip())
CV = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\classical_validation_20261204_145307")
sys.path.insert(0, str(SNAP / "src")); os.environ.setdefault("SECRET_KEY", "x" * 48)
from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
root = SNAP / "art"
ev = HybridEvaluator.load_state(root / "artifacts" / "training_xgboost_fix" / "model", trusted_root=root, require_integrity=True)
ds = {x["id"]: x for x in json.loads((CV / "unseen_test_dataset.json").read_text(encoding="utf-8"))["items"]}
pred = {r["test_id"]: r for r in csv.DictReader(open(CV / "raw_predictions.csv", encoding="utf-8"))}
FN = None
for attr in ("feature_names", "get_feature_names", "names"):
    f = getattr(ev.ml_features, attr, None)
    if f is not None:
        FN = list(f() if callable(f) else f); break
PROV = ["rule-engine", "isolation-forest", "random-forest", "xgboost"]
def vec(text): return np.array(ev.vector(text), dtype=float)
def scaled(text): return ev.scaler.transform(vec(text).reshape(1, -1))[0]
def score(text):
    sc, rep = asyncio.run(ev.score_text_report(text)); return {k: float(v) for k, v in sc.items()}, rep
