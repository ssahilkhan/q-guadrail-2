"""Time kernel evaluations per backend (no server). Standalone diagnostic for defect A."""
import asyncio, sys, time, json
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.evaluation.scan_backends import with_backend
m = HybridEvaluator.load_state(ROOT / "artifacts" / "quantum_model_v2_phase3" / "model", require_integrity=True)
q = m._providers["qsvm"]; print([type(t).__name__ for t in q]); q = [t for t in q if hasattr(t, "_model")][0]
print("provider type", type(q).__name__, [a for a in dir(q) if not a.startswith("__")][:25])
inner = getattr(q, "_model", None) or getattr(q, "model", None)
print("inner", type(inner).__name__)
qs = inner
for attr in ("_model", "model", "qsvm"):
    if hasattr(qs, attr) and not hasattr(qs, "_kernel"): qs = getattr(qs, attr)
print("qsvm", type(qs).__name__, "has _kernel", hasattr(qs, "_kernel"))
k = qs._kernel; print("kernel", type(k).__name__, "shots", k._shots, "backend", type(k.backend).__name__)
sv = getattr(qs, "_support_vectors", None); print("n support", None if sv is None else len(sv))
x1 = list(sv[0]); x2 = list(sv[1])
res = {}
for bid in (None, "local-simulator", "qiskit-aer", "pennylane"):
    mm = qs if bid is None else with_backend(qs, bid)
    kk = mm._kernel
    ts = []
    for i in range(3):
        a = list(sv[(2 * i) % len(sv)]); b = list(sv[(2 * i + 1) % len(sv)])
        t0 = time.perf_counter(); v = kk.evaluate(a, b); ts.append((time.perf_counter() - t0) * 1000)
    res[str(bid)] = {"ms_per_eval": [round(t, 1) for t in ts], "last_value": v, "backend": type(kk.backend).__name__}
    print(bid, res[str(bid)], flush=True)
n = len(sv)
for k_, v in res.items():
    per = min(v["ms_per_eval"]); print(f"{k_:16s} est full scan = {per * n / 1000:.1f} s for {n} support vectors (best per-eval {per} ms)")
