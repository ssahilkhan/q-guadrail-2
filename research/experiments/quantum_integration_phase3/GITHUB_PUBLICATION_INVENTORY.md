# GitHub publication inventory — final

Date 2026-12-06 · Worktree `D:\Projects\Quantum\Q_Gaudrail_main_candidate` · Target `https://github.com/ssahilkhan/q-guardian`, branch `release/main-candidate` (never `main`; no force push; no history rewrite).
Machine-readable list of every path and its class: `data/publication_inventory.json` (569 entries, 0 unclassified). Coverage by area and the decision for each piece of outside work: `RELEASE_COVERAGE_MATRIX.md`.

## 1. Git state at publication

| Item | Value |
|---|---|
| Branch / base HEAD | `release/main-candidate` @ `bd008698b42bb004ec62f5a0fedcd5f47c5d458c` |
| Remote `origin` | `refs/heads/main` and `refs/heads/release/main-candidate` both equal the base HEAD (read-only `ls-remote`, 2026-12-06, immediately before staging) |
| Index before staging | empty |
| Files go in as | explicit paths only, in the commit groups of section 6 (never `git add -A` or `git add .`) |
| Git LFS | **not used.** The largest file is 41,853,701 B (`quantum_model_v2_phase3/model/hybrid_evaluator.joblib`), under GitHub's 50 MB warning and 100 MB limit, so a clone needs no LFS client |

## 2. Classes (569 paths, from `git status` plus the local files hidden by the narrow ignore rules)

| Class | Paths | Size |
|---|---|---|
| **INCLUDE** | 435 (434 added or changed, 1 deletion) | 76.2 MB |
| **REVIEW** (not published: no decision) | 4 | 0.1 MB |
| **EXCLUDE** | 130 | 442.4 MB (of which MongoDB files 434.9 MB) |

Reconciliation with the first proposal (154 paths): groups A to D are unchanged (51 paths) and group E grew from 103 to 122 paths (19 more evidence and report paths); added since: 10 O-A, 5 documentation and 247 curated research paths (including the 24 Phase 1 paths). 51 + 122 + 10 + 5 + 247 = 435.

### Later commits after the first publication

The inventory above (435 INCLUDE paths, `data/publication_inventory.json`) is what the eight release commits published. Two commits followed: `58a5a8b` (test-only: `tests/integration/test_scan_backend_selection.py`, `tests/unit/test_pennylane_scientific.py`) and a closing documentation commit that modifies 6 files (`README.md`, the two final reports, this document, the coverage matrix, `OA_REGRESSION_RESOLUTION.md`) and adds 21 evidence files (`final_validation_evidence/FRESH_CLONE_VERIFICATION.md` and `final_validation_evidence/fresh_clone/`, 11 outputs and 9 scripts). The inventory JSON was not regenerated for them; `git log --stat` is their record.

## 3. INCLUDE, by group

| Group | Paths | Size | Content |
|---|---|---|---|
| O-A. Rule-engine hardening (own commit) | 10 | 0.16 MB | `security/pipeline.py`, `security/models.py`, `quantum/backends/pennylane_backend.py`, `docs/qa/security_metrics.{json,md}`, `tests/security/{corpus,test_evasion_regression}.py`, `tests/unit/test_pennylane_backend.py`, `tests/unit/test_analysis_summary_history_counts.py`, and the corrected `tests/integration/test_runtime_ml_integration.py` |
| A. Backend and tests | 10 | 0.16 MB | `quantum/preprocessing.py`, `quantum/models/qsvm.py`, `evaluation/pipeline.py`, `evaluation/scan_backends.py`, `quantum/backends/qiskit_backend.py`, five tests, `.gitignore` |
| A. Campaign tooling | 9 | 0.09 MB | `scripts/qa/campaign/` |
| B. Default-model wiring | 5 | 0.09 MB | `ml/detectors/hybrid_evaluator.py`, `scripts/ops/provision_model_bundle.py`, `README.md`, two tests |
| B. Default model bundle | 5 | 2.3 MB | `artifacts/campaign_model_v2/` (joblib 2,309,711 B `88b17155…296f`; `params.json` `eabca7c5…ecb3`; sidecar; model card) |
| C. Verified quantum artifact (opt-in) | 7 | 41.9 MB | `artifacts/quantum_model_v2_phase3/` (joblib 41,853,701 B `a7b28a6f…a7f2`, sidecar, params, preprocessing fingerprint, split, notes) |
| D. UI | 15 | 0.26 MB | `console.css`, `index.html`, `analytics.js`, `console.js`, `ui.js`, views `dashboard.js`, `historical.js`, `quantum_intelligence.js`, deletion of `historical_analytics.js`, and tests |
| G. Documentation | 5 | 0.16 MB | `docs/Q_GUARDIAN_CURRENT_ARCHITECTURE.md`, `docs/release/DEFERRED_AND_HELD_WORK.md`, three archived documents in `docs/historical/` |
| H. Curated research | 247 | 11.4 MB | `research/q_guardian_research_study/` (223 files) and Phase 1 `research/experiments/quantum_prompt_detection_50/` (24 files) |
| E. Reports and evidence | 122 | 19.6 MB | `FINAL_Q_GUARDIAN_RELEASE_REPORT.md`, `FINAL_END_TO_END_INTEGRATION_VALIDATION.md`, and `research/experiments/quantum_integration_phase3/` |

Evidence scripts hard-code scratch paths of the machine they ran on; they document what was run and are not runtime code. In evidence outputs created in this final pass, the scratch and home path prefixes were replaced by `<SCRATCH>` and `<HOME>` (nothing else changed). Older evidence outputs and two copied research reports still contain machine paths; none is a credential.

## 4. REVIEW: not published, no decision

`MONGODB_DIAGNOSTIC_REPORT.md`, `RELEASE_REMEDIATION_REPORT.md`, `UI_AUDIT_REVERIFICATION_REPORT.md`, `UI_END_TO_END_AUDIT_REPORT.md` (111 KB). They stay untracked.

## 5. EXCLUDE (130 paths), and held or deferred work

| Class | Paths | Why |
|---|---|---|
| Credentials | 1 | `.env.backup` (bcrypt hash): now git-ignored by a narrow rule |
| MongoDB data and backups | 92 | `mongodb_data_27017/`, `test_mongodb_data/`, `mongodb_backups/` (434.9 MB; possibly real records): now git-ignored by narrow rules |
| Root scratch | 37 | scratch scripts and screenshots: not staged |

Held outside the release: the candidate's own `quantum_model_v2`, and `quantum_model_v1` (both git-ignored by `artifacts/*`, preserved). Deferred: the uncommitted Phase 2 work (O-B). Reasons and what each needs: `docs/release/DEFERRED_AND_HELD_WORK.md`. Third-party datasets and raw research data are not redistributed: `research/q_guardian_research_study/EXTERNAL_DATA.md`. Outside every repository: `D:\Projects\Quantum\GitHub pat.txt` is a credential file; it was not opened and must be revoked.

## 6. Commit plan (O-A first, in its own commit)

1. **O-A**: the 10 hardening paths.
2. **Backend, wiring and tooling**: group A (including `.gitignore`), A campaign tooling, B wiring.
3. **Default model bundle**: `artifacts/campaign_model_v2/`.
4. **Opt-in quantum artifact**: `artifacts/quantum_model_v2_phase3/`.
5. **UI**: group D.
6. **Documentation**: group G.
7. **Curated research**: group H.
8. **Evidence and reports**: group E.

Each commit is staged by explicit path from `data/publication_inventory.json`; the staged list is compared with the inventory before every commit. The push is `origin release/main-candidate` only, a fast-forward from the base HEAD.

## 7. Secret and credential scan

See `final_validation_evidence/remediation/secret_scan_include.json` and `scripts/secret_scan.py`. Scope: every INCLUDE text file. Patterns: private keys, cloud and platform tokens (AWS, GitHub, Hugging Face, Slack, API-key shapes), JWTs, bcrypt hashes, database URLs with credentials, e-mail addresses, quoted secret assignments, and local user paths (informational). Owner-identifying terms were passed at run time (not stored) and searched in text files and in the raw bytes of the binary files other than model pickles.

Limits: pattern matching only; `.joblib` pickles are not text-scanned; PDFs are only searched as raw bytes (compressed text is not searched); a secret in an unusual format would be missed; history before the base commit was not rescanned (already on origin). The scan is re-run on the staged diff before the push.

## 8. Validation summary

Simulated release tree = `git archive` of the base commit plus the INCLUDE set, compared by SHA-256 with the working tree before the commits (416 of 435 paths identical; the 18 evidence and report files written afterwards are the only differences). The pushed branch was then cloned into a new directory and verified in two fresh environments (Qiskit; Qiskit and PennyLane): `pip check` clean, application started from the clone, default model, opt-in model, ML/QML/HYD, explicit backends and simulator labelling checked, and the **entire test suite** run at `58a5a8b`: 5,866 passed / 2 failed / 59 skipped (Qiskit) and 5,901 passed / 2 failed / 24 skipped (Qiskit and PennyLane). The 2 failures are pre-existing (identical on `bd00869`). Four other tests were stale because of O-A and were fixed in the test-only commit `58a5a8b`. Full detail: `final_validation_evidence/FRESH_CLONE_VERIFICATION.md`.
