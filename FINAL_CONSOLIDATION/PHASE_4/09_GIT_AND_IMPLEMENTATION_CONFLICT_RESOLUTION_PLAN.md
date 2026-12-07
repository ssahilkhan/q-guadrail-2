# 09 — Git and Implementation Conflict Resolution Plan

Status: Phase 4 evidence + recommendation. Read-only. **No branch merged, no reset, no cherry-pick, no commit/push.** Data: `implementation_conflict_matrix.csv`, `all_repository_and_worktree_inventory.csv`.

---

## 9.1 Git truth (VERIFIED — corrects Phase 3)

- **HEAD = `e1c4c8c5a788d9f6e9302e26751104a816852753`**, branch `release/v2.0.0-publication`, 2026-12-06 23:26:14 +0530, "chore: organize research reports, scripts, and docs".
- **149 commits** reachable from HEAD; **141** since tag `v1.1.0`.
- Phase 3 report 11's `b5c3f53` is **not** HEAD; it is an ancestor/merge-base (2026-07-19, "feat: complete Module 7 - Risk & Decision Intelligence Engine").
- Working tree: **92 changes = 19 modified, 5 deleted, 68 untracked**.
- `git rev-list --left-right --count HEAD...branch` → first number = commits on HEAD only. **Every local branch is behind HEAD** except `ci/repair-pr-checks`.

| Branch | Tip | Ahead of HEAD | Behind HEAD |
|---|---|---|---|
| release/v2.0.0-publication | e1c4c8c | 0 | 0 |
| release/main-candidate | 216372b | 0 | 14 |
| fix/pr13-release-blockers | 53d1a6d | 0 | 16 |
| **ci/repair-pr-checks** | 57c9b5c | **1** | 32 |
| phase3/quantum-model-v2 | bd00869 | 0 | 32 |
| feature/auth-middleware-wiring | 96dca74 | 0 | 77 |
| integration/recovery-replay / recovery/* | a8f00dd / a813d13 | 0 | 41 |
| integration/unified-inference | 2a0b326 | 0 | 48 |
| integration/phase7 | 264647f | 0 | 51 |
| feature/phase6-deployment-hardening | 208b224 | 0 | 78 |
| feature/phase5-frontend-ops | 0331f8e | 0 | 93 |
| phase2/architecture | 2c8b14f | 0 | 94 |

`ci/repair-pr-checks` is the **only genuinely unmerged branch** (1 commit ahead: gitleaks permissions, Mongo port, fail-fast fix).

**Stale remote refs** listed as `--no-merged`: `origin/ci/repair-pr-checks`, `origin/feat/live-scan-dashboard`, `origin/feature/person4-qa-security-api-testing`, `origin/feature/ui-integration`, `origin/person1/task1-auth`, `origin/person1/training-tasks`, `origin/pr-review-4`. Resolve (fetch/prune or map to a local branch) before any merge decision.

The primary repo dir `D:\Projects\Quantum\Q_Gaudrail` is checked out on `feature/auth-middleware-wiring` @96dca74 (77 behind), NOT the release branch — do not assume it is the integration source.

---

## 9.2 Conflict matrix (required columns)

| Component | Main candidate | Alternative implementation | Differences | Risk | Recommended treatment |
|---|---|---|---|---|---|
| IBM endpoints/backend | UNCOMMITTED `ibm_quantum.py` + `qiskit_backend.py` 35,246 B | none | unique hardware code | High | preserve-first, then commit (isolated) |
| Package refactor | working tree deletes 5 `*_init.py`, adds 4 `__init__.py` | committed HEAD layout | in-progress cleanup | Medium | finish + commit as one isolated change |
| Security auth | `security/auth.py` 51,977 B | phase2 51,112 B + uncommitted sdk auth | main larger/newer; phase2 has sdk extras | Medium | main wins for auth; port phase2 sdk later |
| SDK | `sdk/{client,guardian}.py` | phase2 adds `audit/auth/handles/permissions` | 4 extra modules | Medium | preserve phase2 extras as candidates |
| Response engine | full minus coordinator | phase2 adds `coordinator`, `sdk_plugin`, `notifications/_http` | 3 extra modules | Low-Med | preserve extras; neither is wired |
| Classical pipeline | 50,112 B | max elsewhere 29,994 B | main far newer | High | main wins |
| Hybrid evaluator | 25,252 B | qv2 25,249 B | functional parity | Medium | main wins; keep qv2 tests |
| Quantum bundle | `artifacts/quantum_model_v2_phase3` (7 files) | qv2 `artifacts/quantum_model_v2` (7 files) | joblib/params/preproc **not byte-identical** | High | verify provenance, then choose |
| Quantum preprocessing | 18,846 B | qv2 17,620 B | main newer | Medium | main wins |
| Frontend IBM dashboard | UNCOMMITTED 23,012 B, 2 defects | none | unique | Medium | preserve; fix in 5/6 |
| CI config | HEAD `ci.yml` | `ci/repair-pr-checks` 1 ahead | gitleaks/mongo/fail-fast | Low | merge after approval |
| Campaign model | `campaign_model_v2` (5 files w/ provenance) | qv2 (4 files) | main has docs | High | main wins |
| Pennylane backend | 13,760 B | phase7/unified 13,900 B | larger variant | Medium | compare before choosing |
| Adapters | langgraph real; 6 stubs | older/partial | main most complete | Low-Med | main wins |
| Research workspace | `research/` 418 files | external `Q_Gaudrail_research` (pinned_914dec0) | separate paper scope | Low | keep separate |

**Selection principle:** adjudicate by **verified behavior + evidence + provenance**, not by recency or file size alone. Where main is newer but a variant carries unique modules (phase2 sdk/response) or differs in model payload (qv2 bundle), preserve both and decide with owner.

---

## 9.3 Untracked/uncommitted inventory that must be preserved (VERIFIED)

- main_candidate: IBM endpoint + dashboard + integration test + docs; package refactor (5 deleted, 4 new).
- phase2 worktree: ~168 changes incl. sdk/audit/auth/handles/permissions, response/coordinator, transports, policy hardening, logging/redaction, pennylane backend, tests.
- phase3_qv2: 23 changes incl. `artifacts/quantum_model_v2` bundle, `research/`, `scripts/qa/campaign/`, preprocessing + 3 tests.
- `Q_Gaudrail` primary: ~31 untracked (archify diagrams/scripts).
- `ci/repair-pr-checks`: 1 unmerged commit.

---

## 9.4 Resolution plan (RECOMMENDATION — no action taken)

1. **Snapshot first**: bundle/tag every dirty worktree (patch + bundle) before any merge.
2. **Isolate the package refactor** as its own commit so it does not entangle with IBM code.
3. **Capture IBM feature** as its own commit (endpoints + dashboard + test + docs).
4. **Decide the qv2 bundle** by provenance verification (see 15/16), not by hash equality.
5. **Port phase2 sdk/response extras** as an explicit owner-approved candidate set (not auto-merged).
6. **Merge `ci/repair-pr-checks`** (the only ahead branch) after approval; prune stale remote refs.
7. **Do not rebase or reset** any worktree; reconcile by additive commits and preserved bundles.

This plan is the input to report 10 (Phase 5 sequence). No git operation was performed in Phase 4.
