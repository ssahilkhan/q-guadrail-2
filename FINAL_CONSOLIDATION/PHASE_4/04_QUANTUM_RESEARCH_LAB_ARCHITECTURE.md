# 04 — Quantum Research Lab Architecture (Area B)

Status: Phase 4 evidence report. Read-only. Describes the quantum sub-stack as built and how a research lab (Area B) can be connected to Security Operations (Area A) without compromising either.

Area B = Quantum Research Lab: feature maps, kernels, QSVM/VQC, fusion, backends incl. IBM hardware, experiment provenance.

---

## 4.1 Lab composition (VERIFIED)

| Layer | Module | State |
|---|---|---|
| Models | `quantum/models/qsvm.py` (26,121 B) | Real kernel SVM (`sklearn SVC(kernel="precomputed")`) |
| Models | `quantum/models/vqc.py` (31,157 B) | Implemented; **simulator-only; not wired into scans** |
| Feature maps | `quantum/feature_maps/*` | Implemented (ZZ, Pauli, angle variants) |
| Kernels | `quantum/kernels/*` | Implemented (fidelity/quantum kernels) |
| Preprocessing | `quantum/preprocessing.py` (18,846 B) | Newest in workspace (qv2 had 17,620 B) |
| Fusion | `quantum/fusion/strategies/*` | 6/6 implemented; `INTERFACE_ONLY_STRATEGIES = ()`; live scan = `weighted_voting` |
| Backends | `quantum/backends/{manager,simulator,qiskit_backend,pennylane_backend}.py` | manager 10,599 B; qiskit 35,246 B; pennylane 13,760 B (Phase 7 variant 13,900 B) |

`INTERFACE_ONLY_STRATEGIES = ()` is verified: no fusion strategy is a pure interface stub.

---

## 4.2 Simulator vs hardware — visibly distinct (VERIFIED)

The stack already keeps these separate:
- Simulator/Aer/PennyLane run locally with caps (`_MAX_AER_QUBITS=24`, `_MAX_GATES=100_000`).
- IBM runtime path requires explicit credentials via SecretManager grant `quantum.runtime` (F3: never passed through `provider_options`).
- `_discover_backends` requires `_explicit_credentials` and filters to operational non-simulator backends.
- **Provenance defect**: `provenance()` always returns `execution_kind="hardware"` regardless of actual execution — this must be corrected before any provenance is trusted (G-01).
- **No real QPU job evidence exists anywhere** in the workspace. Hardware path is code-complete-ish but unvalidated.

```mermaid
flowchart TB
  SCAN[live scan] --> PROV[scan_quantum_provider]
  PROV --> QSVM[qsvm]
  QSVM --> FM[feature map] --> K[kernel] --> SVM[SVC precomputed]
  PROV --> FUSE[fusion weighted_voting]
  PROV --> MGR[backend_manager]
  MGR --> SIM[local simulator]
  MGR --> AER[Qiskit Aer]
  MGR --> PL[PennyLane]
  MGR -. explicit creds .-> IBM[IBM runtime]
  IBM -. no QPU evidence .-> X[(none)]
  VQC[VQC simulator-only] -. not wired .-> PROV
  style IBM stroke-dasharray:5 5
  style VQC stroke-dasharray:5 5
```

---

## 4.3 What is research-only vs production-adjacent (VERIFIED)

| Item | Status |
|---|---|
| QSVM | Optional in ML; scan quantum path bounded (20 s, 2 workers, first-N features) |
| VQC | Research-only; not in scan |
| Feature maps / kernels | Used by QSVM path |
| Fusion | All 6 implemented; scan uses weighted_voting only |
| Quantum preprocessing | Used by QSVM path |
| IBM hardware | Code path present; no evidence of real execution |
| qiskit_ibm_runtime | **Not installed / not declared** in `pyproject.toml` |

No quantum-advantage claim is supported by evidence. Phase 2 experiments: external arm_d→JBB ROC-AUC 0.783 / F1 0.721 / FPR 0.42, calibration fails, QSVM AUC 0.500 → **no advantage**. This constrains the lab's integration posture: research results, not production claims.

---

## 4.4 Separation of Area A (Ops) and Area B (Lab) (RECOMMENDATION)

The design goal is to connect the lab to ops **without** letting research experiments affect live scans or security verdicts. Recommended separation:

1. **Namespace separation**: lab endpoints under a dedicated prefix (e.g. `/quantum-lab`), distinct from operational `/analysis` and `/scans`. (Current IBM routes are `/ibm-quantum/*` and are already separate.)
2. **Permission separation**: lab requires `quantum:*` perms plus a lab-only permission; operational scanning never requires hardware perms.
3. **Execution gating**: hardware execution requires explicit credentials + explicit user action; simulators are default; VQC stays research-only unless an owner decision wires it.
4. **Provenance**: every lab artifact records `execution_kind` truthfully (simulator vs hardware) and a job/experiment id; persistence is durable (see 05/07).
5. **Isolation at UI**: the lab dashboard lives under `/ui` lab views; it must not share broken helpers (fix `flashMessage`/`measure` defects first).
6. **No forcing**: live scan never auto-escalates to QSVM/VQC/hardware; quantum is opt-in and bounded.

```mermaid
flowchart LR
  subgraph OPS["Area A - Security Operations"]
    S[scan/analysis]; D[decision]; E[enforcement]
  end
  subgraph LAB["Area B - Quantum Research Lab"]
    L1[experiments]; L2[QSVM/VQC]; L3[backends]; L4[provenance store]
  end
  OPS -. opt-in, bounded QSVM only .-> L2
  LAB --- L3
  L1 --> L4
  E -. never blocked by lab .-> S
```

---

## 4.5 Lab gaps carried forward (VERIFIED; remediation mapping)

| Gap | ID | Target phase |
|---|---|---|
| No QPU evidence; provenance lies | G-01 | 8 |
| IBM history not persisted | G-02 | 5 |
| qiskit_ibm_runtime undeclared | G-03 | 5 |
| VQC not wired | G-13 | 6/8 |
| qv2 bundle provenance/parity | G-09 | 5 |
| No labels / benchmark_v1 missing | G-14/G-22 | 8 |

No source, dependency, backend, or credential was modified in Phase 4. LAB is described as-is + recommendation only.
