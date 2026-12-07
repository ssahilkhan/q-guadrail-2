# 16 — Main Candidate vs Workspace Completeness Report

Status: Phase 4 evidence report + deliverable verification. Read-only.

Answers: what does main_candidate have, what does the wider workspace have that main lacks, and what must be preserved/reconciled. Also records corrections to Phase 3 and verifies the Phase 4 deliverables.

---

## 16.1 Completeness verdict (VERIFIED)

`Q_Gaudrail_main_candidate` @ `e1c4c8c` is the **most complete single tree** for Q-Guardian runtime code, but it is **not self-sufficient**:
- It has 92 uncommitted changes; the IBM feature is untracked.
- Some unique modules live only in `phase2`.
- One branch (`ci/repair-pr-checks`) is unmerged.
- The qv2 model payload differs from the worktree original.

Verdict: **valid base, requires preserve-first consolidation** (report 10).

---

## 16.2 Main candidate — what it has (VERIFIED)

- Full FastAPI app, 52 routes, middleware, lifespan, route-permission guard.
- Detection + decision + degraded-status + ML hybrid evaluator (campaign_model_v2, 5 files w/ provenance docs).
- Quantum: qsvm/vqc/feature_maps/kernels/preprocessing/fusion/backends (qiskit 35,246 B — largest in workspace).
- Full `response/` engine set (minus phase2 extras) and `sdk/{client,guardian}`.
- 3 Mongo repositories + token blocklist + secret manager + audit.
- `artifacts/quantum_model_v2_phase3` (7-file qv2 bundle, repacked) + `research/` 418 files.
- 328 test files; `pyproject` v2.0.0.

## 16.3 What main candidate LACKS vs workspace (VERIFIED; see missing matrix)

| Missing/uncommitted | Where | Action |
|---|---|---|
| IBM endpoints/dashboard/test tracked status | main (untracked) | capture + commit |
| phase2 `sdk/{audit,auth,handles,permissions}.py` | phase2 worktree | port-or-defer (owner) |
| phase2 `response/{coordinator,sdk_plugin,notifications/_http}` | phase2 worktree | port-or-defer (owner) |
| qv2 payload provenance parity | phase3_qv2 | verify (payload differs) |
| CI repair commit | ci/repair-pr-checks | merge after approval |
| Larger PennyLane variant | phase7/unified | compare |
| Real QPU evidence | nowhere | Phase 8 (authorized only) |
| Ground-truth labels | nowhere | Phase 8 |
| `benchmark_v1` data | nowhere (manifest only) | Phase 8 |

---

## 16.4 Corrections to Phase 3 (authoritative for Phase 4)

1. **HEAD**: `e1c4c8c5…` is HEAD; `b5c3f53…` is an ancestor/merge-base. Reachable commits = **149** (not 190); 141 since `v1.1.0`.
2. **`sdk/` and `response/` exist in main** (Phase 3 said absent). They are unwired, not missing.
3. **qv2 bundle largely integrated**: present as `artifacts/quantum_model_v2_phase3`; only payload bytes differ → downgrade "unintegrated" to "provenance parity pending".
4. **`models/loading.py`**: Phase 3 "no containment/no checks" was **overstated**. Actual: trusted-root containment + size cap + sidecar existence checks present; **missing real sha256 compare** and explicit symlink rejection; docstring misleading; `joblib.load()` at `:178` remains unsafe unpickle.
5. **Dirty count**: 92 (19 M / 5 D / 68 ??) now, vs Phase 3's 87.
6. **Branches**: all behind HEAD except `ci/repair-pr-checks` (1 ahead). Many Phase 3 "unmerged" branches are simply **ancestors**.
7. **IBM files unique to main** (correctly identified in Phase 3, now hash-confirmed).
8. **UI defects persist**: 9 `flashMessage`, 3 `measure` (confirmed at HEAD working tree).

---

## 16.5 Phase 4 deliverable verification

Reports (16) in `FINAL_CONSOLIDATION\PHASE_4\`:
01_COMPLETE_CURRENT_ARCHITECTURE · 02_APPLICATION_COMPONENT_AND_DEPENDENCY_MAP · 03_SECURITY_OPERATIONS_ARCHITECTURE · 04_QUANTUM_RESEARCH_LAB_ARCHITECTURE · 05_IBM_QUANTUM_INTEGRATION_BLUEPRINT · 06_CLASSICAL_QUANTUM_HYBRID_INTEGRATION_DESIGN · 07_DATABASE_AND_DATA_ARCHITECTURE · 08_SECURITY_ARCHITECTURE_AND_REMEDIATION_PLAN · 09_GIT_AND_IMPLEMENTATION_CONFLICT_RESOLUTION_PLAN · 10_PHASE_5_CONTROLLED_CONSOLIDATION_SEQUENCE · 11_REMAINING_PHASE_DEPENDENCY_AND_DELIVERY_MAP · 12_PHASE_4_FINAL_ARCHITECTURE_AND_INTEGRATION_REPORT · 13_COMPLETE_WORKSPACE_AND_PROJECT_DIRECTORY_INVENTORY · 14_ALL_WORKTREES_AND_IMPLEMENTATION_ORIGIN_MAP · 15_CROSS_PROJECT_IMPLEMENTATION_COMPARISON · 16_MAIN_CANDIDATE_VS_WORKSPACE_COMPLETENESS_REPORT.

CSVs (12):
component_dependency_matrix · architecture_component_inventory · implementation_conflict_matrix · integration_dependency_matrix · security_remediation_priority · phase5_consolidation_sequence · carried_forward_gap_mapping · workspace_project_inventory · all_repository_and_worktree_inventory · cross_project_feature_comparison · implementation_origin_and_history · main_candidate_missing_implementation_matrix.

Diagrams are editable Mermaid in 01/02/03/04/05/06/07/09/10/11/14.

Constraints honored: no source/dep/DB/port/credential/test/git change; no IBM job; Phase 1–3 untouched; `GitHub pat.txt` not read.

---

## 16.6 Stop point

Phase 4 deliverables are complete. **Awaiting owner approval (report 12 §12.4) before Phase 5.** No further action is taken automatically.
