# Research questions — what the recorded evidence supports

Every figure below is read from an artifact in this repository (path given). Where the repository holds no evidence, the answer says so. Nothing was run on quantum hardware; all quantum numbers are simulator results.

## 1. Does combining rule-based and classical ML detection improve protection against agent attacks?

**Against prompt-injection prompts: yes for ML over rules alone, but the fusion adds little over the best single ML model. Against *agent* attacks: not measured.**

Evidence (`research/q_guardian_research_study/quantum_advantage/CLASSICAL_VS_QUANTUM_RESULTS.csv`, 226 public deepset prompts, 10 seeds, `EXPERIMENTAL_FINDINGS.md` §3.1):

| Arm | ROC-AUC | Recall | FPR |
|---|---|---|---|
| Rule engine alone (seed 0) | 0.53 | 0.15 | 0.00 |
| Classical fusion (rule + IF + RF + XGB) | 0.907 | 0.742 | 0.102 |
| Random forest alone | 0.906 | 0.809 | 0.154 |

- Rules are precise but low-recall; ML supplies the recall. Fusion trades some of RF's recall for a lower false-positive rate. It does not beat RF on AUC.
- `research/.../ml_contribution_audit/ML_CONTRIBUTION_AUDIT.md`: the *decision* is computed from findings; ML alone can never cause review/block (it only raises the score, capped by rule weight). ML changed 2 of 100 decisions.
- External generalisation is poor: on the frozen JBB set (200 prompts) fusion F1 is 0.038 (`artifacts/experiments/report.md`). Both pools were authored in-house or small; treat the numbers as mechanism, not field performance.

## 2. Does the quantum component give a measurable benefit over equivalent classical models?

**No. Not demonstrated.** (`quantum_advantage/EXPERIMENTAL_FINDINGS.md` §0, simulator only.)

- Hybrid minus classical fusion, ROC-AUC: +0.0012, 95% CI [−0.004, +0.008] — no gain.
- QSVM vs an RBF-SVM on the same 5 features: −0.043 AUC (CI [−0.058, −0.027]), worse in 10/10 seeds. It is also worse than its own closed-form kernel.
- The shipped QSVM circuit is a product state (no entanglement); its ideal kernel has an exact classical closed form.
- The later multi-seed run (`artifacts/experiments/qsvm_multiseed/summary.json`, other training pool) shows QSVM test F1 0.646 vs RF 0.455 / XGB 0.496 / RBF-SVM 0.542, but RBF-SVM has higher ROC-AUC (0.785 vs 0.730). The F1 edge is not an AUC edge and is not an advantage claim.
- **Quantum v3 follow-up** (`research/quantum_v3/`): with sentence-embedding features and a tuned kernel, quantum reaches about 0.86 AUC same-source (tie with classical: +0.008, CI includes 0) but is 0.02-0.03 AUC worse on a new data source. The entangling ZZ map is worst. Still no advantage.
- Hardware and richer entangling maps were not tested: the broader question is untested, not refuted. The Quantum Lab shows these numbers as recorded.

## 3. RAM, CPU and latency costs of each configuration

Measured (same document set, `quantum_advantage/RESOURCE_ACCOUNTING.csv`; 16-core machine):

| Config | Training (324 prompts) | Scan latency (cold, serial) | Memory / size |
|---|---|---|---|
| Classical (rule+IF+RF+XGB) | 0.77 s | 15.6 ms (deployed API mean 40 ms) | 1.5 MB checkpoint; process RSS with classical-only model not recorded |
| Hybrid (+QSVM, simulator) | 103.8 s (≈140×; 52,650 kernel circuits) | 359.6 ms, p95 377 ms (≈23×; 210 circuits × 128 shots); 27 ms with cached kernel values | 23.8 MB checkpoint (kernel cache); RSS 364 MB after load vs 206 MB bare interpreter; 320 MB peak working set during scoring |

Measured today in the Quantum Lab (`/api/v1/quantum/compare`, local simulator): classical providers ≈ 20–70 ms, QSVM provider ≈ 0.2–1.5 s per prompt. CPU utilisation was **not** recorded separately; the repository has no CPU-percent measurement, so none is claimed. IBM hardware latency/queue cost is unmeasured (no QPU run exists).

## 4. Can Q-Guardian protect tool calls and sensitive data, not just incoming prompts?

**Partly, not as a detector.**

- Present: the runtime tracks tool invocations (`runtime/context.py`, `ToolExecutionTracker`), the policy engine and response engine can act on decisions, and log redaction masks secrets in logs (`logging/redaction.py`).
- Absent: no detector classifies tool-call arguments, tool outputs or retrieved content for injection or sensitive-data leakage. The ML audit also records that indirect injection is missed by both rules and model. So today it screens **prompts**; tool-call/data-exfiltration screening would be new work.

## 5. AgentDojo and Agent Security Bench performance

**Not evaluated — no results exist.** AgentDojo appears only as a citation and as a gated dataset entry in `src/q_guardian/benchmark/registry.py` (`ibm/agentdojo`); Agent Security Bench appears nowhere in code or results. Running them needs the benchmark harnesses, a tool-using agent and LLM access, none of which are part of this project. No score is claimed.
