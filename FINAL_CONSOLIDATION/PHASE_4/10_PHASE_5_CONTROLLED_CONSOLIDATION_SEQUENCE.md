# 10 — Phase 5 Controlled Consolidation Sequence

Status: Design/recommendation. **Phase 5 has NOT started.** This report specifies the dependency-aware first consolidation phase and exactly which files are in scope. Data: `phase5_consolidation_sequence.csv`, `integration_dependency_matrix.csv`.

Guiding rule: **preserve before you change; integrate in isolated, reversible commits; never destroy history.**

---

## 10.1 Preconditions (must all hold before Phase 5 starts)

- Owner approves the Phase 4 decision package (report 12).
- A full workspace snapshot exists (patch + bundles for every dirty worktree).
- No Phase 4 artifact is overwritten; Phase 1–4 reports remain intact.
- Docker not started, Mongo not reconfigured, no secrets printed.

---

## 10.2 Phase 5 objective

Establish a single trustworthy integration base from the current HEAD (`e1c4c8c`) by: capturing all uncommitted unique work, completing the in-progress package refactor, and de-risking the highest-severity data/security gaps — **without** merging speculative branches or rewriting history.

---

## 10.3 Sequence (dependency-ordered)

```mermaid
flowchart TB
  S1[1. Snapshot whole workspace] --> S2[2. Capture untracked IBM feature]
  S2 --> S3[3. Commit package refactor isolated]
  S3 --> S4[4. Verify qv2 bundle provenance]
  S4 --> S5[5. Candidate-port phase2 sdk/response extras]
  S3 --> S6[6. Compare pennylane variant]
  S2 --> S7[7. IBM experiment persistence]
  S2 --> S8[8. Declare qiskit_ibm_runtime]
  S5 --> S9[9. Fix IBM dashboard helpers]
  S3 --> S10[10. Scope analysis history]
  S3 --> S11[11. Legacy loader hash compare]
  S1 --> S12[12. Merge ci/repair-pr-checks]
  S3 --> S13[13. Reconcile ports/config]
  S11 --> S14[14. Data/labels groundwork]
```

| # | Action | Files/components | Depends on | Risk if skipped | Owner decision |
|---|---|---|---|---|---|
| 1 | Snapshot workspace | all dirty worktrees (patch+bundle) | — | lose uncommitted work | no |
| 2 | Capture IBM feature | `api/v1/endpoints/ibm_quantum.py`, `ui/.../ibm_quantum_dashboard.js`, IBM test, docs | 1 | hardware code lost | no |
| 3 | Commit package refactor (isolated) | 5 deleted `*_init.py`, 4 new `__init__.py` | 1 | ambiguous HEAD vs tree | no |
| 4 | Verify qv2 bundle | `artifacts/quantum_model_v2_phase3/*` vs qv2 `artifacts/quantum_model_v2/*` | 1 | wrong model provenance | yes |
| 5 | Candidate-port phase2 extras | `sdk/{audit,auth,handles,permissions}.py`, `response/engine/coordinator.py`, `response/sdk_plugin.py`, `response/notifications/_http.py` | 3 | capability loss | yes |
| 6 | Compare PennyLane variant | `quantum/backends/pennylane_backend.py` (main 13,760 vs phase7 13,900) | 3 | regression | yes |
| 7 | IBM persistence | new `quantum_experiments` repo + endpoints | 2 | provenance lost | no |
| 8 | Declare runtime dep | `pyproject.toml` (qiskit_ibm_runtime) | 2 | hardware import fails | no |
| 9 | Fix dashboard | `ibm_quantum_dashboard.js` (9 flashMessage, 3 measure) | 2/5 | UI broken | no |
| 10 | Scope history | `api/v1/endpoints/analysis.py:130`, repo + index | 3 | High exposure | no |
| 11 | Loader integrity | `models/loading.py` | 3 | weak integrity | no |
| 12 | Merge CI branch | `ci.yml` from `ci/repair-pr-checks` (57c9b5c) | 1 | CI drift | yes |
| 13 | Ports/config | `run.py` 8080 / Docker 8000 / `.env` 27117 / CI 27018 | 3 | deploy failures | yes |
| 14 | Data groundwork | labels / `benchmark_v1` presence | 11 | no supervised data | yes |

---

## 10.4 Phase 5 acceptance criteria

1. Every dirty worktree has a verified snapshot artifact (patch + bundle, sha256 recorded).
2. IBM feature is tracked in git with the UI defects fixed (9 `flashMessage`→`toast`, 3 `measure`→`measurements`).
3. Package refactor committed as one change; app starts and `validate_route_permissions` passes.
4. qv2 bundle provenance resolved and documented (payload parity OR explicit choice with rationale).
5. Phase 2 sdk/response extras either ported (owner-approved) or explicitly preserved-and-deferred.
6. IBM experiment history is durable (Mongo `quantum_experiments`) with truthful `execution_kind`.
7. `qiskit_ibm_runtime` declared; `pip check`/import test passes.
8. Analysis history is scoped by principal; a second user cannot read another's history (test).
9. Legacy loader computes and compares sha256 and rejects symlinks; docstring matches behavior.
10. `ci/repair-pr-checks` merged (or explicitly rejected with rationale); ports reconciled to one source of truth.
11. No source, test, or dataset destroyed; no history rewritten; no IBM job submitted; no credential printed.

---

## 10.5 Explicitly out of scope for Phase 5

- Wiring response enforcement into the live request path (Phase 6).
- VQC productionization (Phase 6/8).
- Real QPU execution as a claim (only under authorized, evidenced Phase 8 run).
- Any rebase/reset/cherry-pick of historical branches.
- Deleting legacy implementations.

This report is a plan only. Nothing in Phase 5 was executed.
