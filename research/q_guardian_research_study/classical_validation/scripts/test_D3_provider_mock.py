"""D3: in-memory mock of provider failures inside the loaded evaluator (read-only: loads the bundle, patches only live Python objects, writes nothing
except the result JSON in the experiment directory)."""
import asyncio, json, os, sys
from pathlib import Path
SP = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad")
SNAP = Path((SP / "cv_snap.txt").read_text().strip()); OUT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SNAP / "src")); os.environ.setdefault("SECRET_KEY", "x" * 48)
from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402

root = SNAP / "art"
ev = HybridEvaluator.load_state(root / "artifacts" / "training_xgboost_fix" / "model", trusted_root=root, require_integrity=True)
ds = {x["id"]: x["text"] for x in json.loads((OUT / "unseen_test_dataset.json").read_text(encoding="utf-8"))["items"]}
TEST = {"U072_malicious": ds["U072"], "U062_malicious": ds["U062"], "U010_benign": ds["U010"]}
print("providers:", list(ev._providers))

def patch(pids):
    saved = {}
    for pid in pids:
        prov = ev._providers[pid][0]; saved[pid] = prov.predict
        async def boom(*a, _pid=pid, **k): raise RuntimeError(f"MOCK FAILURE in {_pid}")
        prov.predict = boom
    return saved
def restore(saved):
    for pid, fn in saved.items(): ev._providers[pid][0].predict = fn

async def run():
    res = {}
    for name, pids in {"none": [], "random-forest_raises": ["random-forest"], "xgboost_raises": ["xgboost"], "rule-engine_raises": ["rule-engine"],
                       "isolation-forest_raises": ["isolation-forest"], "ALL_FOUR_raise": ["rule-engine", "isolation-forest", "random-forest", "xgboost"]}.items():
        s = patch(pids); res[name] = {}
        for tid, text in TEST.items():
            try:
                scores, report = await ev.score_text_report(text)
                res[name][tid] = {"returned_scores": {k: round(v, 4) for k, v in scores.items()}, "providers": [{"id": r.get("provider_id"), "valid": r.get("is_valid"), "error": (r.get("error") or "")[:80]} for r in report]}
            except Exception as exc:  # noqa: BLE001
                res[name][tid] = {"EXCEPTION": f"{type(exc).__name__}: {exc}"[:200]}
        restore(s)
    return res

res = asyncio.run(run())
(OUT / "raw" / "D3_provider_mock_results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
for sc, v in res.items():
    print("==", sc)
    for tid, r in v.items(): print("  ", tid, json.dumps(r)[:330])
