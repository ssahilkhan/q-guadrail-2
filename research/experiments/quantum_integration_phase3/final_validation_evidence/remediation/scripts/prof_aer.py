import sys, time, random, asyncio
from pathlib import Path
ROOT=Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.evaluation.scan_backends import with_backend
from q_guardian.quantum.backends.qiskit_backend import _dict_to_quantum_circuit
from qiskit import transpile
m=HybridEvaluator.load_state(ROOT/"artifacts"/"quantum_model_v2_phase3"/"model", require_integrity=True)
qs=[t for t in m._providers["qsvm"] if hasattr(t,"_model")][0]._model
sv=[list(map(float,r)) for r in qs._support_vectors]
mm=with_backend(qs,"qiskit-aer"); k=mm._kernel; be=k.backend
print("config opt level", be._config.optimization_level, "seed", be._config.seed, "backend", be._backend)
random.seed(1); x=[random.uniform(.2,3) for _ in range(5)]
def circ(a,b):
    e1=k._feature_map.encode(a); e2=k._feature_map.encode(b); return k._build_kernel_circuit(e1.circuit,e2.circuit)
N=20; T={"build":0,"transpile_l1":0,"transpile_l0":0,"run":0}
for s in sv[:N]:
    t=time.perf_counter(); c=circ(x,s); qc=_dict_to_quantum_circuit(c); T["build"]+=time.perf_counter()-t
    t=time.perf_counter(); tr1=transpile(qc,be._backend,optimization_level=1); T["transpile_l1"]+=time.perf_counter()-t
    t=time.perf_counter(); tr0=transpile(qc,be._backend,optimization_level=0); T["transpile_l0"]+=time.perf_counter()-t
    t=time.perf_counter(); r=be._backend.run(tr1,shots=2048).result(); T["run"]+=time.perf_counter()-t
print({k:round(v/N*1000,1) for k,v in T.items()}, "ms/eval over",N)
print("gates after l1 transpile:", len(tr1.data), "depth", tr1.depth(), "| l0:", len(tr0.data))
