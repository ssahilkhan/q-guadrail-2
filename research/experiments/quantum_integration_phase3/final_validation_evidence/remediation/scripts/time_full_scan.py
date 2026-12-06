"""Time one full scan-equivalent (new point vs every support vector) per backend. Diagnostic for defect A."""
import sys, time, random
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.evaluation.scan_backends import with_backend
m = HybridEvaluator.load_state(ROOT / "artifacts" / "quantum_model_v2_phase3" / "model", require_integrity=True)
prov = [t for t in m._providers["qsvm"] if hasattr(t, "_model")][0]; qs = prov._model
sv = [list(map(float, r)) for r in qs._support_vectors]; print("n_sv", len(sv), "dim", len(sv[0]))
random.seed(5); x = [random.uniform(0.2, 3.0) for _ in range(len(sv[0]))]
which = sys.argv[1:] or ["local-simulator", "pennylane", "qiskit-aer"]
for bid in which:
    mm = with_backend(qs, bid); k = mm._kernel
    t0 = time.perf_counter(); first = k.evaluate(x, sv[0]); t_first = time.perf_counter() - t0
    t0 = time.perf_counter()
    for s in sv[1:]: k.evaluate(x, s)
    tot = time.perf_counter() - t0 + t_first
    print(f"{bid:16s} first eval {t_first*1000:8.1f} ms | full {len(sv)} evaluations {tot:7.2f} s | mean {tot/len(sv)*1000:6.1f} ms", flush=True)
