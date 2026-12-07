# Phase 5A — Outstanding Risks & Unresolved Decisions Register

**Date:** 2026-12-07  
**Status:** COMPLETE — Compiled from Phase 4.1 discovery, Phase 5A preservation, and owner decisions D-001..D-008.

---

## 1. Outstanding Risks (Ranked by Severity × Likelihood)

| Risk ID | Risk Description | Severity | Likelihood | Impact | Mitigation Status | Owner Decision Required |
|---|---|---|---|---|---|---|
| R-001 | **benchmark_v1 data file MISSING** — Manifest claims 9,781 rows (SHA256 verified), but no matching .jsonl file found in any repository | CRITICAL | HIGH | Dataset authority unverified; cannot validate largest claimed training set | Marked MISSING-UNVERIFIED (D-006); no fabrication | D-006 APPROVED — Flag as MISSING |
| R-002 | **No real QPU execution** — IBM hardware code exists in 11 repos but qiskit_ibm_runtime not declared; token only local; docs explicitly negative | CRITICAL | CONFIRMED | Architecture claims hardware integration but evidence shows simulation-only | Documented as "hardware-capable, not hardware-validated" | D-003: No QPU without explicit approval |
| R-003 | **Cross-user analysis-history access** — Live MongoDB has auth DISABLED; analysis_history accessible across users; no row-level security | CRITICAL | HIGH | Data leakage between users; compliance violation | Auth disabled on live 27017; P0 security finding G-04 | Security remediation matrix (G-04) |
| R-004 | **Package refactor incomplete** — 87 changes (19M, 5D, 63U); _init__.py deleted, __init__.py untracked; import compatibility unverified | HIGH | HIGH | Broken imports possible; entry points may fail; tests may not cover new packages | Preserved in isolation (D-002); validation pending | D-002: Inspect before completion |
| R-005 | **Model provenance gaps** — campaign_model_v2 SHA256 matches NO recorded training run (12 runs, 9 saved no model); quantum bundles unclear training | HIGH | CONFIRMED | Cannot prove production model training data; reproducibility broken | Documented; arm_d (6,269 rows) preserved for retraining (D-005) | D-005: Validate before retrain |
| R-006 | **Port configuration drift** — All 11 repos point MongoDB to 27117 (dead); live on 27017; API on 8000; only 2 repos have real .env | HIGH | CONFIRMED | Deployment failures; connection errors; inconsistent configs | Baseline documented (D-004); .env.example update needed | D-004: 27017/8000 baseline |
| R-007 | **10 separate git histories** — No unified commit graph; each repo independent; cherry-picking for Phase 5 requires manual history reconciliation | HIGH | CONFIRMED | Lost context; duplicate work; missed commits | Snapshots created; unified timeline pending | Phase 5E task |
| R-008 | **IBM untracked files promotion** — 8 untracked files in main_candidate; secret scan clean but ownership/completeness unverified | MEDIUM | MEDIUM | Incomplete IBM integration if promoted prematurely; secret leak risk | Secret scan done; D-001 safeguards defined | D-001: Promote after verification |
| R-009 | **Embedded MongoDB dirs unattached** — 2 WiredTiger dirs (214MB + 216MB) + JSON backups only in main_candidate; live counts unverified | MEDIUM | LOW | 27117-era operational history (51 unique prompts) recoverable but not yet recovered | Hashes verified; D-003: preserve, no attach yet | D-003: No attach without approval |
| R-010 | **QuantumDevTOOL exclusion** — Separate project in workspace (was listed, now missing); unclear if related | LOW | LOW | Accidental inclusion in consolidation | Confirmed missing from workspace; exclude explicitly | D-003: Exclude entirely |
| R-011 | **Docker daemon not running** — Cannot verify containerized deployment configs across 11 repos | LOW | MEDIUM | Deployment configs untested | Daemon not started (read-only); manual review only | Phase 5B task |
| R-012 | **qiskit_ibm_runtime not declared** — Optional dependency missing from all 11 repos' requirements | MEDIUM | CONFIRMED | Hardware path un-installable; simulation-only | D-007: Add as optional with docs | D-007: Add with safeguards |

---

## 2. Unresolved Owner Decisions (Post D-001..D-008)

| Decision ID | Question | Context | Options | Recommendation | Status |
|---|---|---|---|---|---|
| UD-001 | **Import audit scope for package refactor** | 87 changes; _init__.py vs __init__.py; legacy adapters/ still present | A) Full grep + fix all imports before Phase 5B<br>B) Phase 5B with import fixes as part of integration<br>C) Defer to Phase 5C | **A** — Fix imports first to avoid cascade failures | PENDING |
| UD-002 | **Test coverage for new packages** | backends/, detectors/, fusion/, pipelines/ have no visible dedicated tests | A) Write tests before integration<br>B) Run existing test suite; add gaps later<br>C) Accept current coverage | **B** — Run suite first; identify gaps | PENDING |
| UD-003 | **Adapter stubs fate** | 5 stubs in adapters/ (autogen, crewai, google_adk, openai_agents, semantic_kernel) | A) Remove stubs (dead code)<br>B) Migrate to new package structure<br>C) Keep as-is for future | **A** — Remove; not implemented in 2+ years | PENDING |
| UD-004 | **MongoDB auth enablement** | Live 27017 has auth DISABLED; P0 finding G-04 (global history exposure) | A) Enable auth before Phase 5B<br>B) Enable in Phase 5C with user migration<br>C) Document as known risk for now | **A** — Auth required for production | PENDING |
| UD-005 | **27117-era JSON recovery target** | 435 docs, 51 unique prompts; staging DB or file archive? | A) Import to staging MongoDB (ops history)<br>B) Keep as JSON archive (no DB)<br>C) Both | **A** — Staging DB for operational history queries | PENDING |
| UD-006 | **Model retraining authorization** | arm_d 6,269 rows validated; campaign_model_v2 provenance gap | A) Authorize retraining with arm_d + full provenance<br>B) Ship campaign_model_v2 as-is with gap documented<br>C) Deprecate campaign_model_v2; use arm_d directly | **A** — Retrain with provenance (D-005 validation first) | PENDING |
| UD-007 | **Research workspace integration depth** | Classical validation (recall 0.30), quantum no-advantage, paper drafts, peer review | A) Archive only; findings in architecture docs<br>B) Integrate validation code into test suite<br>C) Full research repo as submodule | **A** — Archive + findings integration (D-008) | PENDING |
| UD-008 | **Phase 5A → 5B gate criteria** | What defines "sufficiently complete" for Phase 5A? | A) All 9 preservation reports + risk register + security matrix<br>B) Owner review of all reports<br>C) Automated checks pass | **A + B** — Reports complete + owner sign-off | PENDING |

---

## 3. Process Conflicts & Resource Constraints

| Conflict | Description | Impact | Resolution |
|---|---|---|---|
| OpenCode process status | Competing agent process may be running | Snapshot integrity risk; file locks | **REQUIRES VERIFICATION** (Task 9) |
| Git repository locks | 11 repos; concurrent operations could corrupt | Data loss risk | Sequential processing only; no parallel git ops |
| MongoDB live instance | Single host MongoDB shared by all | Attach tests would affect live data | No attach without explicit approval |
| Disk space | 355 MB main_candidate.zip + 1.55 GB repo + backups | Backup operations may fill disk | Monitor before large operations |

---

## 4. Phase 5A → 5B Gate Checklist

| Gate Criterion | Status | Evidence |
|---|---|---|
| All 11 repos snapshotted | ✅ | PHASE_5A_SNAPSHOT_MANIFEST.csv |
| File hashes recorded | ✅ | PHASE_5A_FILE_HASHES_MANIFEST.csv |
| Recovery verification complete | ✅ | PHASE_5A_RECOVERY_VERIFICATION.md |
| Git repo/worktree status | ✅ | PHASE_5A_GIT_REPO_WORKTREE_STATUS.md |
| IBM files preserved + secret scanned | ✅ | PHASE_5A_IBM_FILE_PRESERVATION_REPORT.md |
| Package refactor preserved | ✅ | PHASE_5A_PACKAGE_REFACTOR_PRESERVATION_REPORT.md |
| Database dirs preserved | ✅ | PHASE_5A_DATABASE_DIRECTORY_PRESERVATION_REPORT.md |
| Outstanding risks registered | ✅ | This document |
| Security remediation matrix | ⏳ PENDING | Task 8 |
| OpenCode process verified | ⏳ PENDING | Task 9 |
| Owner review of all reports | ⏳ PENDING | Required before Phase 5B |

---

## 5. Escalation Path

| Trigger | Escalation To | Action |
|---|---|---|
| OpenCode process conflict detected | Owner | STOP Phase 5A; resolve process ownership |
| Snapshot hash mismatch | Owner | STOP; investigate corruption |
| Secret found in IBM files | Owner | STOP; rotate credentials; re-scan |
| Package refactor breaks entry points | Owner | STOP Phase 5B; fix imports first |
| Live MongoDB affected | Owner | STOP; restore from backup |

---

## 6. Compliance Confirmation

✅ No decisions made beyond D-001..D-008  
✅ No risks resolved without owner input  
✅ No process conflicts assumed resolved  
✅ All items traceable to Phase 4.1 evidence  
✅ Register preserved for Phase 5B planning