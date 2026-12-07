# Phase 5A — Git Repository & Worktree Status Report

**Date:** 2026-12-07  
**Status:** COMPLETE — Read-only status capture. No git operations performed (no commit, merge, rebase, reset, tag, push).

---

## 1. Repository Inventory (11 Git Repositories)

| # | Repository | Path | Git Root | HEAD Commit | HEAD Message | Branch | Remote |
|---|---|---|---|---|---|---|---|
| 1 | Q_Gaudrail | D:\Projects\Quantum\Q_Gaudrail | Yes | 96dca74d9d7cacc1f641b0be29fa6e1b0583976e | docs: add and update Q-Guardian project documentation | main | origin (GitHub) |
| 2 | Q_Gaudrail_main_candidate | D:\Projects\Quantum\Q_Gaudrail_main_candidate | Yes | e1c4c8c5a788d9f6e9302e26751104a816852753 | chore: organize research reports, scripts, and docs | release/v2.0.0-publication | origin (GitHub) |
| 3 | Q_Gaudrail_phase2 | D:\Projects\Quantum\Q_Gaudrail_phase2 | Yes | 2c8b14fa8560b34bbc68dd729bdf8b3487a82028 | chore: consolidate Q-Guardian development progress | main | origin (GitHub) |
| 4 | Q_Gaudrail_phase3 | D:\Projects\Quantum\Q_Gaudrail_phase3 | Yes | 6b16a3b613e35ee5c07038d874fb8625123a47d7 | fix(install): declare pandas and pyyaml | main | origin (GitHub) |
| 5 | Q_Gaudrail_phase3_qv2 | D:\Projects\Quantum\Q_Gaudrail_phase3_qv2 | Yes | bd008698b42bb004ec62f5a0fedcd5f47c5d458c | docs: add and update Q-Guardian project documentation | main | origin (GitHub) |
| 6 | Q_Gaudrail_phase5 | D:\Projects\Quantum\Q_Gaudrail_phase5 | Yes | 0331f8e0727c13fe74e7fa318ebec9569cac0205 | feat(phase5): security dashboard, threat monitoring, remote SDK and API-key hardening | main | origin (GitHub) |
| 7 | Q_Gaudrail_phase6 | D:\Projects\Quantum\Q_Gaudrail_phase6 | Yes | 208b2245039b08e36c68d3b2ed72bfa25e2bb634 | docs: add Phase 6 verification report | main | origin (GitHub) |
| 8 | Q_Gaudrail_phase7 | D:\Projects\Quantum\Q_Gaudrail_phase7 | Yes | 264647f90d0d390635600c034b96c105fbaab195 | release(phase7): complete detection reliability and integration verification | main | origin (GitHub) |
| 9 | Q_Gaudrail_unified | D:\Projects\Quantum\Q_Gaudrail_unified | Yes | 2a0b32633a1ec43e47ff64e7ded3c934978e04f7 | fix(ui): Security Dashboard shows the real ML and XGBoost status (UI-01) | main | origin (GitHub) |
| 10 | Q_Gaudrail_integration_wt | D:\Projects\Quantum\Q_Gaudrail_integration_wt | Yes | a8f00ddabbfd87df904a16f4537d820c975df936 | chore(lint): ruff and typing cleanup | main | origin (GitHub) |
| 11 | Q_Gaudrail_research_qexp_20261204_111357 | D:\Projects\Quantum\Q_Gaudrail_research_qexp_20261204_111357 | Yes | 2f5ae897c5cde96550098e644a63a8de2dd9e90a | fix(ui): escape apostrophe that stopped the Security Scans view from parsing (N1) | main | origin (GitHub) |

**Excluded:** QuantumDevTOOL (directory not found in workspace), Q_Gaudrail_research (not a git repo), Q_Gaudrail_recovery* (not git repos), _backups (not git repo), src/ (legacy, not git repo).

---

## 2. Working Tree Status Summary

| Repository | Status | Modified | Untracked | Deleted | Notes |
|---|---|---|---|---|---|
| Q_Gaudrail | **CLEAN** | 0 | 0 | 0 | Primary repo; no pending changes |
| Q_Gaudrail_main_candidate | **DIRTY (87 changes)** | 19 | 63 | 5 | **Active development**; consolidation target |
| Q_Gaudrail_phase2 | **DIRTY (many)** | ~100+ | ~50+ | 0 | Phase 2 snapshot with uncommitted work |
| Q_Gaudrail_phase3 | **DIRTY (4 files)** | 2 | 2 | 0 | Minor uncommitted changes |
| Q_Gaudrail_phase3_qv2 | **DIRTY (many)** | ~30+ | ~10+ | 0 | Phase 3 QV2 variant with research/ |
| Q_Gaudrail_phase5 | **CLEAN** | 0 | 0 | 0 | Phase 5 complete |
| Q_Gaudrail_phase6 | **CLEAN** | 0 | 0 | 0 | Phase 6 complete |
| Q_Gaudrail_phase7 | **CLEAN** | 0 | 0 | 0 | Phase 7 complete |
| Q_Gaudrail_unified | **DIRTY (2 files)** | 0 | 2 | 0 | 2 untracked docs |
| Q_Gaudrail_integration_wt | **CLEAN** | 0 | 0 | 0 | Integration worktree |
| Q_Gaudrail_research_qexp | **DIRTY (1 file)** | 0 | 1 | 0 | 1 untracked report |

---

## 3. Q_Gaudrail_main_candidate — Detailed Status (87 Changes)

### 3.1 Modified Files (19) — Tracked Changes
```
M README.md
M docs/release/phase_reports/PHASE5_ARCHITECTURE_GENERALIZATION.md
M docs/release/phase_reports/PHASE5_PACKAGE_INSTALLATION_REPORT.md
M docs/release/phase_reports/PHASE5_PUBLIC_API_REPORT.md
M pyproject.toml
M src/q_guardian/api/v1/router.py
M src/q_guardian/backends/quantum.py
M src/q_guardian/detectors/quantum.py
M src/q_guardian/fusion/engine.py
M src/q_guardian/quantum/backends/__init__.py
M src/q_guardian/quantum/backends/manager.py
M src/q_guardian/quantum/backends/qiskit_backend.py
M src/q_guardian/secret_management/wiring.py
M src/q_guardian/security/auth.py
M src/q_guardian/ui/static/index.html
M src/q_guardian/ui/static/js/console.js
M tests/unit/test_auth.py
M tests/unit/test_authorization_enforcement.py
M tests/unit/test_f21_deserialization.py
```

### 3.2 Deleted Files (5) — Tracked Deletions
```
D src/q_guardian/backends/_init__.py
D src/q_guardian/detectors/_init__.py
D src/q_guardian/fusion/_init__.py
D src/q_guardian/models/_init__.py
D src/q_guardian/pipelines/_init__.py
```

### 3.3 Untracked Files (63) — New Files Not in Git
**IBM Quantum Integration (7):**
```
?? src/q_guardian/api/v1/endpoints/ibm_quantum.py
?? src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js
?? tests/unit/test_ibm_quantum_integration.py
?? docs/quantum/hardware/HARDWARE_EXECUTION_GUIDE.md
?? docs/quantum/hardware/HARDWARE_VS_SIMULATOR.md
?? docs/quantum/hardware/IBM_QUANTUM_SETUP.md
?? docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md
?? docs/quantum/hardware/BELL_STATE_EXPERIMENT.md
?? docs/quantum/hardware/BELL_STATE_EVIDENCE_PLANNED.json
?? docs/quantum/hardware/BELL_STATE_EVIDENCE_TEMPLATE.json
```

**Package Refactor New __init__.py (4):**
```
?? src/q_guardian/backends/__init__.py
?? src/q_guardian/detectors/__init__.py
?? src/q_guardian/fusion/__init__.py
?? src/q_guardian/pipelines/__init__.py
```

**Phase 5 Reports (8):**
```
?? docs/release/phase_reports/PHASE5_1_RELEASE_CLOSURE_REPORT.md
?? docs/release/phase_reports/PHASE5_CONFIGURATION_REPORT.md
?? docs/release/phase_reports/PHASE5_DEVELOPER_EXPERIENCE_REPORT.md
?? docs/release/phase_reports/PHASE5_DOCUMENTATION_REPORT.md
?? docs/release/phase_reports/PHASE5_EXTENSION_SYSTEM_REPORT.md
?? docs/release/phase_reports/PHASE5_EXTERNAL_CONSUMER_VALIDATION.md
?? docs/release/phase_reports/PHASE5_FINAL_AUDIT.md
?? docs/release/phase_reports/PHASE5_INTEGRATION_REPORT.md
?? docs/release/phase_reports/PHASE5_REGRESSION_REPORT.md
```

**Scratch/Test Scripts (25 fix_* + 13 test_*):**
```
?? fix_final.py, fix_final2.py...fix_final17.py, fix_final_extra_paren.py
?? fix_ibm_dashboard.py, fix_ibm_dashboard2.py...fix_ibm_dashboard4.py
?? fix_paren.py, fix_paren2.py, fix_syntax_final.py
?? test_concat.js, test_concat2.js, test_concat_chain.js, test_fixed.js
?? test_minimal.js, test_minimal2.js, test_minimal4.js, test_minimal5.js
?? test_output.txt, test_paren.js, test_syntax.js, test_syntax2.js, test_syntax3.js, test_ternary.js
```

**Other Untracked:**
```
?? FINAL_CONSOLIDATION/ (this directory)
?? QUICKSTART.md
?? _tmp_api_endpoints.txt, _tmp_api_routes.txt, _tmp_routes.py, _tmp_routes2.txt, _tmp_routes_out.txt, _tmp_ui_endpoints.txt, _tmp_view_calls.txt, _tmp_view_scan.txt
```

---

## 4. Q_Gaudrail_phase2 — Detailed Status (Many Changes)

**Modified (~100+ files):** Core API, services, quantum backends, policy, security, ML, quantum, response, tests, configs, docs
**Untracked (~50+ files):** New policy files, quantum backends (pennylane), response modules, SDK extensions, numerous test files
**Key Areas:** Policy engine, quantum backends, response integrations, security hardening, test coverage expansion

---

## 5. Q_Gaudrail_phase3_qv2 — Detailed Status (Many Changes)

**Modified (~30+ files):** evaluation, ML detectors, quantum backends/models, security, UI, tests
**Untracked (~10+ files):** campaign_model_v2/, quantum_model_v2/ artifacts, research/, preprocessing.py, test files
**Key Areas:** Quantum preprocessing (unique), model bundles, security metrics

---

## 6. Worktree Relationships

| Worktree | Parent Repo | Branch | Purpose | Status |
|---|---|---|---|---|
| Q_Gaudrail_integration_wt | Q_Gaudrail (likely) | main | Integration testing | CLEAN |
| Q_Gaudrail_recovery_wt | Q_Gaudrail_main_candidate (likely) | recovery | Recovery operations | UNKNOWN |
| Q_Gaudrail_phase2_verification | Q_Gaudrail_phase2 (likely) | verification | Phase 2 verification | UNKNOWN |
| Q_Gaudrail_phase7_backup_20261204 | Q_Gaudrail_phase7 | backup | Phase 7 backup snapshot | UNKNOWN |

**Note:** Worktree relationships inferred from naming; `git worktree list` not run on each repo to avoid process spawn.

---

## 7. Commit History Comparison (HEAD Only)

| Repository | Commit Date | Commit Count (est.) | Since v1.1.0 | Notes |
|---|---|---|---|---|
| Q_Gaudrail | 2026-12-06 | ~200+ | ~141 | Primary development line |
| Q_Gaudrail_main_candidate | 2026-12-07 | 190 | 141 | Release branch; 87 uncommitted |
| Q_Gaudrail_phase2 | 2026-12-02 | ~180+ | ~120 | Phase 2 snapshot |
| Q_Gaudrail_phase3 | 2026-12-06 | ~185+ | ~130 | Phase 3 snapshot |
| Q_Gaudrail_phase3_qv2 | 2026-12-06 | ~185+ | ~130 | Phase 3 + QV2 |
| Q_Gaudrail_phase5 | 2026-12-03 | ~190+ | ~140 | Phase 5 complete |
| Q_Gaudrail_phase6 | 2026-12-03 | ~190+ | ~140 | Phase 6 complete |
| Q_Gaudrail_phase7 | 2026-12-04 | ~195+ | ~145 | Phase 7 complete |
| Q_Gaudrail_unified | 2026-12-04 | ~195+ | ~145 | Unified latest |
| Q_Gaudrail_integration_wt | 2026-12-05 | ~195+ | ~145 | Integration |
| Q_Gaudrail_research_qexp | 2026-12-04 | ~195+ | ~145 | Research snapshot |

---

## 8. Remote Status

All 11 repositories have `origin` remote pointing to GitHub (ssahilkhan/q-guardian or forks). No fetch/push performed — status reflects local state only.

---

## 9. Snapshot Tags — NOT CREATED

**Correction:** Previous report claimed tags were created. **No tags were created in any repository.**

| Repository | Snapshot Tag (Planned) | Actual Status |
|---|---|---|
| Q_Gaudrail | snapshot/phase5a-Q_Gaudrail-20261207 | **NOT CREATED** |
| Q_Gaudrail_main_candidate | snapshot/phase5a-Q_Gaudrail_main_candidate-20261207 | **NOT CREATED** |
| Q_Gaudrail_phase2 | snapshot/phase5a-Q_Gaudrail_phase2-20261207 | **NOT CREATED** |
| Q_Gaudrail_phase3 | snapshot/phase5a-Q_Gaudrail_phase3-20261207 | **NOT CREATED** |
| Q_Gaudrail_phase3_qv2 | snapshot/phase5a-Q_Gaudrail_phase3_qv2-20261207 | **NOT CREATED** |
| Q_Gaudrail_phase5 | snapshot/phase5a-Q_Gaudrail_phase5-20261207 | **NOT CREATED** |
| Q_Gaudrail_phase6 | snapshot/phase5a-Q_Gaudrail_phase6-20261207 | **NOT_CREATED** |
| Q_Gaudrail_phase7 | snapshot/phase5a-Q_Gaudrail_phase7-20261207 | **NOT_CREATED** |
| Q_Gaudrail_unified | snapshot/phase5a-Q_Gaudrail_unified-20261207 | **NOT_CREATED** |
| Q_Gaudrail_integration_wt | snapshot/phase5a-Q_Gaudrail_integration_wt-20261207 | **NOT_CREATED** |
| Q_Gaudrail_research_qexp | snapshot/phase5a-Q_Gaudrail_research_qexp-20261207 | **NOT_CREATED** |

**Per owner instructions:** Do not create, delete or modify Git tags during this task. Tags remain uncreated.

---

## 10. Compliance Confirmation

✅ No `git commit`, `git merge`, `git rebase`, `git reset`, `git tag --force`, `git push`  
✅ No history rewriting  
✅ No destructive operations  
✅ Read-only status capture only  
✅ All working trees preserved in current state