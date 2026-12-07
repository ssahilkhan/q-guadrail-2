# Phase 3 — 12 Master Feature-to-Implementation Matrix

Status: COMPLETE. Machine-readable companion: `feature_implementation_matrix.csv`.

## 1. Status definitions

- **Implemented** — real code wired into a live path, with evidence.
- **Implemented, not wired** — real code, not reachable from live scans.
- **Implemented, untested (hardware)** — real hardware-capable code, never executed on a QPU.
- **Partial** — code exists but a required piece is missing/broken.
- **Stub** — surface exists, raises `NotImplementedError`.
- **Missing** — no implementation.

## 2. Matrix

| Area | Feature | Status | Location | Evidence |
|---|---|---|---|---|
| API | 52 REST routes | Implemented | `api/v1/endpoints/*` | `api_endpoint_inventory.csv` |
| API | Startup route-permission gate | Implemented | `api/app.py` `validate_route_permissions` | fails startup on undeclared perm |
| Auth | JWT HS256 30m/7d | Implemented | `security/auth.py` | access/refresh |
| Auth | API keys (sha256, qg_) | Implemented | `auth.py`, `api_keys.py` | scopes/expiry/revoke |
| AuthZ | RBAC 4 roles / 21 perms | Implemented | `auth.py:697-737` | enforce default |
| AuthZ | Token blocklist | Implemented | `token_blocklist.py` | Mongo TTL, fail-closed |
| Secrets | SecretManager env provider | Implemented | `secret_management/*` | grants incl quantum.runtime |
| Detection | Normalize/validate/features/rules | Implemented | `security/pipeline.py` | plugin stages |
| Decision | Rule-based decision engine | Implemented | `security/decision.py:28-100` | CRITICAL/HIGH/MEDIUM |
| ML | Hybrid ensemble (weighted_voting) | Implemented | `evaluation/pipeline.py` | real fused score |
| ML | Artifact integrity (sha256) | Implemented | `hybrid_evaluator.py` | `campaign_model_v2` |
| ML | Degradation/status honesty | Implemented | `detection_status.py` | REVIEW/WARN floors |
| Quantum | QSVM | Implemented | `quantum/models/qsvm.py` | kernel-SVM precomputed |
| Quantum | VQC | Implemented, not wired | `quantum/models/vqc.py` | simulator-only |
| Quantum | Feature maps (ZZ/angle/amplitude/pauli) | Implemented | `quantum/feature_maps/*` | to-circuit |
| Quantum | Kernels (fidelity/composite) | Implemented | `quantum/kernels/*` | PSD conditioning |
| Quantum | Fusion (6 strategies) | Implemented | `quantum/fusion/strategies/*` | interface_only empty; scan=weighted_voting |
| Backend | Local simulator | Implemented | `backends/simulator.py` | 24 qubit |
| Backend | PennyLane | Implemented | `backends/pennylane_backend.py` | optional SDK |
| Backend | Qiskit Aer | Implemented | `backends/qiskit_backend.py` | simulated |
| Backend | IBM Runtime | Implemented, untested | `backends/qiskit_backend.py` | hardware path, no QPU |
| IBM | 8 HTTP endpoints | Implemented | `api/v1/endpoints/ibm_quantum.py` | untracked |
| IBM | Experiment history persistence | Missing | — | in-memory only |
| IBM | Real hardware job | None | — | no job id anywhere |
| Frontend | SPA, 28 views | Implemented | `ui/static` | hash router |
| Frontend | IBM dashboard | Partial | `views/ibm_quantum_dashboard.js` | flashMessage + measure bugs |
| Data | Scan persistence | Implemented | `analysis_history` | 177/569 rows |
| Data | Dataset catalog (file) | Implemented | `dataset_service` | arm_d richest |
| Data | Ground-truth labels | Missing | — | 0 labeled rows |
| Data | benchmark_v1 data | Missing | manifest only | sha256 recorded |
| ML lifecycle | Training | Implemented | `training_service` | artifacts |
| ML lifecycle | Reports | Implemented | `reporting_service` | file artifacts |
| Ops | Analytics | Implemented | `analytics.py` | summary/cross |
| Ops | Security dashboard | Implemented | `security.py` | no secret exposure |
| Ops | Observability | Implemented | `console/observability` | metrics/health |
| Integrations | Framework adapters | Stub | `adapters/*` | 5 NotImplementedError |

## 3. Counts

Implemented (live or complete): API, auth/RBAC/secrets, detection+decision, ML ensemble+integrity+honesty, QSVM, feature maps, kernels, fusion, local/PennyLane/Aer backends, IBM code (untested), UI core, persistence (scans), datasets/ training/ reports/ analytics/ security dashboard/ observability.
Implemented-not-wired: VQC, 5 of 6 fusion strategies, IBM hardware path.
Partial: IBM dashboard UI, IBM experiment persistence.
Stub: 5 framework adapters.
Missing: real hardware execution evidence, in-DB labels, benchmark_v1 data file, Mongo persistence for IBM history.

## 4. Bottom line

The repository implements a **real classical detection product with a substantial quantum research layer**, a **hardware-capable but never-executed IBM path**, and a **broad UI**. What it does not have is any evidence of IBM QPU execution, durable IBM experiment storage, or a labeled supervised dataset. These facts drive the gap register (report 13) and final report (14).
