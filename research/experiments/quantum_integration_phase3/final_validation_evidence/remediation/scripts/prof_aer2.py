import sys, time, random
from pathlib import Path
ROOT=Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.evaluation.scan_backends import with_backend
from q_guardian.quantum.backends.qiskit_backend import _dict_to_quantum_circuit
from qiskit import transpile
m=HybridEvaluator.load_state(ROOT/"artifacts"/"quantum_model_v2_phase3"/"model", require_integrity=True)
qs=[t for t in m._providers["qsvm"] if hasattr(t,"_model")][0]._model
sv=[list(map(float,r)) for r in qs._support_vectors]
k=with_backend(qs,"qiskit-aer")._kernel; be=k.backend; aer=be._backend
print("native ops:", sorted(aer.configuration().basis_gates)[:60])
random.seed(1); x=[random.uniform(.2,3) for _ in range(5)]
def circ(a,b): return k._build_kernel_circuit(k._feature_map.encode(a).circuit,k._feature_map.encode(b).circuit)
names=set()
diffs=[]; t_fast=0; N=40
for s in sv[:N]:
    qc=_dict_to_quantum_circuit(circ(x,s)); names|={i.operation.name for i in qc.data}
    tr=transpile(qc,aer,optimization_level=1)
    r1=aer.run(tr,shots=2048,seed_simulator=7).result().get_counts()
    t=time.perf_counter(); r2=aer.run(qc,shots=2048,seed_simulator=7).result().get_counts(); t_fast+=time.perf_counter()-t
    p=lambda c:sum(v for kk,v in c.items() if kk.replace(" ","")[-1]=="0")/2048  # single measured clbit
    diffs.append(abs(p(r1)-p(r2)))
print("circuit op names:", names, "| fast-path ms/eval:", round(t_fast/N*1000,1), "| max |P0 diff| transpiled vs direct (same seed):", max(diffs))
