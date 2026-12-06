# Deferred and held work — not part of this release

Written 2026-12-06 on the owner's decisions. Nothing listed here was deleted, moved or overwritten.

## 1. Deferred: uncommitted Phase 2 security and architecture work (O-B)

**Decision: deferred. Not merged into this release because it has not been independently verified.**

| Item | Value |
|---|---|
| Location | `D:\Projects\Quantum\Q_Gaudrail_phase2`, branch `phase2/architecture` @ `2c8b14f` (an ancestor of this release) |
| State | **Uncommitted**: 174 files: 120 modified and 54 untracked (a default `git status` shows 168 lines because it collapses untracked folders) |
| Preservation | Worktree untouched. A read-only SHA-256 manifest of all 174 files is in `research/experiments/quantum_integration_phase3/final_validation_evidence/remediation/phase2_worktree_manifest.json`. Recompute and compare to detect any later change |
| Its own status | Its `docs/audit/PHASE2_FINAL_BLOCKER_REPORT.md` says "Phase 2 is NOT claimed complete until OpenCode re-verifies" and notes that the original 40-file test selection could not be reconstructed |

### What it contains that is not in this release (line-presence comparison, 2026-12-06)
* 67 of the 174 files are already identical to the release. 81 modified files differ: 1,456 of 2,067 added lines (70%) already exist in the release, and 38 of those files are below 95%. 26 files are new and absent.
* Largest gaps: `src/q_guardian/sdk/guardian.py` (106 of 136 added lines absent), `security/auth.py` (74 of 145), `logging/config.py` (49 of 56), `response/notifications/{email,teams,slack,webhook}.py`, `response/engine/response_engine.py`, `risk/actions/{notifier,responders}.py`, `scripts/ci_init_db.py`, `api/v1/endpoints/api_keys.py`.
* New files absent: `sdk/{auth,permissions,handles,audit}.py`, `response/engine/coordinator.py`, `response/transports/smtp.py`, `response/notifications/_http.py`, `response/sdk_plugin.py`, `docs/PHASE2_ARCHITECTURE.md`, four reports under `docs/audit/`, and 13 test files (`test_sdk_auth`, `test_sdk_authz`, `test_sdk_handles_and_audit`, `test_sdk_operation_coverage`, `test_jwt_rotation`, `test_log_redaction*`, `test_phase2_*`, `test_ci_init_db`, `tests/response/test_coordinator_e.py`, `test_transports_e.py`).
* **Not determined:** which of the absent lines were superseded on purpose by later release code and which are genuinely missing. The percentages come from comparing text, not from running Phase 2's tests.

### Why it is deferred
It touches authentication, authorization, secrets handling and the SDK. Merging unverified changes there into a release whose validation did not include them would invalidate that validation and could weaken security. The release's current security posture is the committed history plus the O-A rule-engine change.

### Independent verification still required before it can ship
1. Commit the worktree to a branch of its own (preserving the state), so it has a reviewable identity.
2. Reconcile the 81 differing files line by line against the release and record, for each, whether the release version is intended to supersede it.
3. A security review of the authentication, RBAC, JWT-rotation, SDK-authorization and log-redaction changes by someone other than their author.
4. Run the Phase 2 suites in a clean checkout and reproduce its reported results (its own report cites 4,542 passed in its tree and 14 of 14 mutants killed; neither was reproduced here), including the response and SDK suites.
5. Re-verify with the independent reviewer its report asks for (OpenCode).
6. Merge on a branch off the release, then repeat the release validation: targeted tests, end-to-end API/database run, default/opt-in/HYD checks, clean-clone install.
7. Update `docs/architecture/Q_GUARDIAN_CURRENT_ARCHITECTURE.md` and the SDK and security documentation.

## 2. Held outside the production release: the other `quantum_model_v2`

| Item | Value |
|---|---|
| Artifact | `artifacts/quantum_model_v2/` in the candidate working tree: `hybrid_evaluator.joblib` 2,473,436 B (SHA-256 begins `f8d2de31…`), sidecar, `params.json` (git-ignored by `artifacts/*`) |
| Why held | A different model from the verified `quantum_model_v2_phase3`, with no evaluation record, no recorded preprocessing fingerprint and 32 shots against 2048. It shares the name of the verified model's original working name, which invites confusion |
| What is preserved | The artifact, its sidecar and the evidence that describes it stay in place. Nothing was changed |
| Before it could ship | A documented training record, a holdout evaluation with confidence intervals on data it never saw, a preprocessing fingerprint, a model card, and its own integration test and validation run |

`artifacts/quantum_model_v1/` (4.8 MB, git-ignored) is likewise not in the release and no decision to publish it has been made; its regression test skips on a clean clone.

## 3. Research and data

* The complete original research workspace is preserved; a curated copy is in `research/q_guardian_research_study/` (see `ORIGINAL_WORKSPACE.md` there, which also holds the manifest digest).
* Third-party and raw datasets are not redistributed; retrieval requirements and the unverified licence status are in `research/q_guardian_research_study/EXTERNAL_DATA.md`.

## 4. Other items left out, and why

| Item | Reason |
|---|---|
| Four root reports (`MONGODB_DIAGNOSTIC_REPORT.md`, `RELEASE_REMEDIATION_REPORT.md`, `UI_AUDIT_REVERIFICATION_REPORT.md`, `UI_END_TO_END_AUDIT_REPORT.md`) | Awaiting a decision; one mentions local paths |
| Architecture and data-flow diagrams, `phases_notes.docx`, scratch scripts in `D:\Projects\Quantum\Q_Gaudrail` | Generated or scratch; accuracy not checked |
| `QUANTUM_PHASE2_VERIFICATION.md`, its results JSON, and `FOCUSED_FUSION_RULE_ENGINE_INVESTIGATION.md`; E1–E5 folder `quantum_experiments_qexp_20261204_111357` | In side worktrees, untracked, not yet read for stale claims; preserved in place |
| MongoDB data folders, `.env.backup`, root scratch scripts and screenshots | Local data or credentials; now covered by narrow `.gitignore` rules (data and env backups) or simply not proposed (scratch) |
