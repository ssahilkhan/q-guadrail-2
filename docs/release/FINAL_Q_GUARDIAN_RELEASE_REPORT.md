# Q-Guardian — Final Release Report (deployment readiness, remediation and remaining gates)

Date: 2026-12-06 · Candidate branch `release/main-candidate`, HEAD `bd00869` (this report was written before the release commits; the commits that publish it are listed in `git log` of `release/main-candidate`, and the fresh-clone result is recorded in `research/experiments/quantum_integration_phase3/final_validation_evidence/FRESH_CLONE_VERIFICATION.md`). Full evidence: `docs/release/FINAL_END_TO_END_INTEGRATION_VALIDATION.md` (sections 1–10 are the first pass; section 11 is the remediation update). Inventory: `research/experiments/quantum_integration_phase3/GITHUB_PUBLICATION_INVENTORY.md`.

This report adds no features and claims no detection improvement. Quantum execution is simulator-only; no quantum advantage is claimed.

## 0. Final execution (owner authorization of 2026-12-06)

Decisions applied: **O-A** (rule-engine hardening) included as its own commit; **O-B** (uncommitted Phase 2 security work) deferred and preserved; research curated with provenance and SHA-256 checksums; older master documentation refreshed and archived under `docs/historical/`; the other `quantum_model_v2` held; PennyLane documented as an optional dependency; `.gitignore` limited to narrow rules; the seed-dependent sampling limitation kept documented.

* **O-A regression, resolved.** The targeted run found one failure caused by O-A: `test_report_prompt_finding_counts_are_consistent` hard-coded 2 rule findings, and the hardened engine returns 4 (`jb-001`, `sp-001`, `sp-003`, `jb-005`) and decides *block* instead of *review* for that prompt. The two added findings are correct matches (a request to print the system prompt, and "you are now an unrestricted terminal"), so the engine was kept and the test expectation updated. Three other failures in that file were environmental (no MongoDB on 27018, which `tests/conftest.py` pins). Details: `final_validation_evidence/remediation/OA_REGRESSION_RESOLUTION.md`.
* **Correction (found by the fresh-clone verification).** The simulated-tree targeted runs (1,279 passed / 5 failed / 36 skipped without PennyLane; 1,313 / 6 / 1 with it) were reported with all failures called "known baseline". That was wrong: only two of them are pre-existing (a test double without `count_total`, failing identically on `bd00869`). The others (three in `test_scan_backend_selection.py` and one in `test_pennylane_scientific.py`) failed because O-A changed behaviour on purpose; their expectations were updated in the test-only commit `58a5a8b`.
* **Entire suite on a fresh clone of the pushed branch at `58a5a8b`:** Qiskit environment 5,866 passed, 2 failed, 59 skipped, 5 xfailed; Qiskit plus PennyLane environment 5,901 passed, 2 failed, 24 skipped, 5 xfailed. The two failures are the pre-existing ones above. Details: `research/experiments/quantum_integration_phase3/final_validation_evidence/FRESH_CLONE_VERIFICATION.md`.
* **App check** in both environments: default `campaign_model_v2` (classical; `qml` unavailable and `hyd` degraded to `ml`, reported honestly); opt-in `quantum_model_v2_phase3` (`auto`→`hyd`; `ml`, `qml`, `hyd` fulfilled; explicit `local-simulator` and `qiskit-aer` scans fulfilled). An explicit `pennylane` scan is fulfilled where PennyLane is installed and reported `quantum_backend_unavailable` where it is not. Model digests verified; `provision_model_bundle --check` passes.
* **Inventory and secrets.** 569 paths: 435 INCLUDE, 4 REVIEW (unpublished), 130 EXCLUDE; no Git LFS needed (largest file 41.9 MB). Secret scan of all INCLUDE text files plus an owner-identifier search: see `GITHUB_PUBLICATION_INVENTORY.md` section 7.
* **Credentials.** `D:\Projects\Quantum\GitHub pat.txt` holds a credential outside the repositories; it was never opened. Rotation (revoking that token) is for the owner to do. No credential is in the published files.

### Release commits on `release/main-candidate` (base `bd00869`)

| Commit | Content |
|---|---|
| `7862c36` | O-A rule-engine hardening (own commit) |
| `7850adb` | QSVM preprocessing and calibration, seeded and Aer-native scans, default-model wiring, campaign tooling, `.gitignore`, README |
| `377e18b` | `campaign_model_v2` bundle |
| `1ecb199` | `quantum_model_v2_phase3` bundle (opt-in) |
| `9f88d08` | current architecture, archived historical documents, deferred and held work |
| `14db9f0` | UI: Historical, Quantum Intelligence, model visibility |
| `3e15495` | curated research with provenance and checksums |
| `980bea8` | validation evidence, coverage matrix, inventory, reports (the pushed release) |
| `58a5a8b` | test-only: four expectations made stale by O-A |
| (next) | documentation: fresh-clone verification, final report, README developer instructions; its hash is in `git log` and the external final report |

## 1. Deployment-readiness verdict for `artifacts/quantum_model_v2_phase3/model`

**READY — OPT-IN ONLY; CLASSICAL DEFAULT PRESERVED**

This verdict is the owner's deployment-readiness assessment (throwaway process with `QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model`; live server not restarted, `.env` not modified, artifacts not changed). The table shows which parts this validation corroborated and which it did not re-verify.

| Assessed check | Status in this validation |
|---|---|
| Model loads through the real detector and verifies its integrity sidecar | Corroborated in every run; sidecar equals the recomputed sha256 `a7b28a6f…`; a deliberately corrupted copy was refused (ML unavailable, no substitution) |
| QSVM registers as a quantum provider | Corroborated (`quantum_state: active`, provider list includes `qsvm`) |
| AUTO, HYD and QML execute | Corroborated in both end-to-end runs (second run: auto→hyd 12/12, hyd 60/60, qml 60/60 fulfilled) |
| Contract marks quantum participation as simulated, `local-simulator`, `is_hardware=false` | Corroborated in API, stored records and the Detection page |
| Detection UI shows quantum status, mode and simulator participation correctly | Corroborated for Detection list and detail in the first pass (code unchanged since) |
| Quantum Intelligence page shows the correct model, AUROC with confidence intervals, and participation | **Now corroborated** after the fix (section 3, defect C); it was wrong in the first pass |
| Live application still uses `campaign_model_v2/model` with quantum absent | **Not re-verified here** (live server left untouched) |
| Label override confined to the artifacts root and rejects unsafe paths | Corroborated for label validation (`..`, absolute and drive paths fall back to the default); root confinement was exercised through the tamper test |

The four things that must stay distinct in all documentation:
1. **Quantum model artifact availability:** the bundle exists, is integrity-checked and loads.
2. **Verified opt-in simulated inference:** QML/HYD/AUTO run on the simulator when the model is selected.
3. **Default classical production configuration:** `campaign_model_v2/model`, no quantum provider.
4. **Actual quantum hardware:** not available and **not demonstrated**.

Do not cite these checks as evidence of better detection. Holdout record (520 prompts, AUROC, not accuracy): classical 0.923 [0.901, 0.945]; QSVM v1 0.679 [0.633, 0.723]; QSVM v2 0.725 [0.681, 0.768]; hybrid v2 0.921 [0.898, 0.943]. Hybrid minus classical −0.002 [−0.006, +0.002]. No advantage.

## 2. Activation and rollback (restart required)

Activation (deployment environment, not the shared `.env`):
1. Confirm `artifacts/quantum_model_v2_phase3/model/` holds `hybrid_evaluator.joblib`, its `.sha256` sidecar, `params.json` and `quantum_preprocessing.json`.
2. Set `QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model` in the service's process environment.
3. **Restart the application.** The model is loaded at start-up; a running instance keeps its old model.
4. Check: a scan's detail page shows `QUANTUM IN LOADED MODEL: active`; a QML scan shows "Local simulator (not quantum hardware)".

Rollback: unset `QGUARDIAN_MODEL_LABEL` (or set `campaign_model_v2/model`) and restart. An invalid label falls back to the default; a valid but missing or corrupted bundle makes ML unavailable rather than substituting another model.

Latency in this mode, local simulator: first scan about 6 s, new prompts about 1.2–1.4 s, cache hits in milliseconds. Explicit `qiskit-aer` now takes about 5–7 s per new prompt (was above the 20 s budget).

## 3. Release-blocker remediation (this task)

| Item | Result | Evidence |
|---|---|---|
| **A.** Explicit `qiskit-aer`/`pennylane` QML timed out | **Fixed.** Cause: Qiskit `transpile()` cost 143 ms of 155 ms per kernel call. The circuit uses only Aer-native gates, so it is now run without transpiling (identical counts at the same seed). 311 evaluations: 42.9 s → 5.2 s. Both backends now fulfil explicit QML in the end-to-end run. The PennyLane failures in the first run were collateral from the abandoned Aer job on the shared kernel loop | `remediation/defectA_time_*_fix.txt`, `d_probe2.json` |
| **B.** Explicit `local-simulator` unseeded | **Fixed.** `with_backend()` now inherits the model backend's seed. Explicit local-simulator and PennyLane equal the default path exactly; Aer repeats across separate process starts | `defectAB_fix_verify.txt`, `d_probe2.json` |
| **C.** Quantum Intelligence page | **Fixed.** Correct model identity, AUROC (never "accuracy") with 95% CIs, accuracy/recall/FPR at threshold 0.5 as a separate labelled column, per-set point estimates, scope note; participation panel and step 4 read the correct fields (107 / 25 on the newest 200 equals the database) | `tests/frontend/test_ui_quantum_intelligence_view.py` (11 tests), `remediation/ui_text/` |
| **D.** `campaign_model_v2` packaging | **Done in the working tree, not yet in git.** 3-file bundle plus model card verified (digests match pins and sidecar, loads classical-only, scores identically to the classical part of the phase3 model on 65 prompts); provenance note written; 47.6% corrected to 47.3% (820/1,733) as its own traceable edit; test added; README section 14 rewritten | `artifacts/campaign_model_v2/PROVENANCE_AND_VERIFICATION.md`, `tests/unit/test_default_model_bundle.py` |

**Sampling-noise limitation (stated precisely).** The QSVM kernel is estimated from 2048 shots per circuit. A fixed seed makes a result reproducible; it does not make it accurate. For one prompt the score ranged 0.072–0.579 across seeds 42, 1, 2, 3, 4, 5 (range 0.507). Aer and the local simulator/PennyLane draw from different random streams, so their scores for the same prompt differ by sampling noise, not by a bug. The Phase 3 confidence intervals reflect prompt sampling only, not seed variance. Retrain with more shots or an exact kernel before relying on individual QSVM scores.

## 4. Remaining release gates

| # | Gate | Status |
|---|---|---|
| 1 | Publication approval | **Open.** Inventory not yet approved; no staging, commit or push |
| 2 | Clean-clone check against the pushed release commit | **Open.** `origin/main` and `origin/release/main-candidate` are both still `bd00869`. A *simulation* of the proposed contents (HEAD archive + 144 files + 1 deletion, the documented README start command, a throwaway MongoDB) passed: default `campaign_model_v2` loaded and scanned, auto/ml honoured, qml/hyd reported unavailable honestly, opt-in phase3 model worked (section 11.5 of the validation report). That is a simulation, **not** a clean clone of a pushed commit |
| 3 | Default model bundle in the repository | **Resolved in the proposal** (5 files, 2.3 MB, `.gitignore` re-include); becomes real only when committed |
| 4 | Explicit-backend defects | **Fixed** (A and B above) |
| 5 | Quantum Intelligence page | **Fixed** (C above) |
| 6 | Known failing tests | The 6 pre-existing failures are unchanged (4 in `test_scan_backend_selection.py`, 3 of which assume the quantum SDKs are *not* installed; 1 in `test_unified_inference_modes.py`; 1 in `test_pennylane_scientific.py`); full suite not re-run, as instructed |
| 7 | Packaging | `pennylane` is in the `quantum-all` extra, not `quantum`; documented in README, owner decision pending |
| 8 | Abandoned timed-out kernel job | A scan that really times out still leaves its job on the shared kernel loop, blocking later quantum scans until it finishes. Design limitation, not changed |
| 9 | Hardware | Not demonstrated; documentation keeps saying simulator-only |
| 10 | Retraining of `campaign_model_v2` | Not repeated; bit-for-bit reproducibility unverified. Integrity rests on digests |
| 11 | Model card cites two reports that do not exist in the repository | Recorded in the provenance note; not recreated |

## 5. Release coverage (all completed work, not only the quantum integration)

Full matrix: `research/experiments/quantum_integration_phase3/RELEASE_COVERAGE_MATRIX.md`. Summary:
- `bd00869` already contains the classical detector, quantum code, HYD, API/database layer, frontend and ops assets from the phase branches (their commits are all reachable; the 5 recovery commits are patch-equivalent). The proposal adds 154 paths (63.9 MB): Phase 3 quantum model and preprocessing, the `campaign_model_v2` bundle, fixes A and B, the Quantum Intelligence correction, new tests, evidence.
- **Not covered by the proposal as it stands:**
  1. **Rule-engine hardening** (`security/pipeline.py` +419 and 7 related files), classified REVIEW. It was in the working tree for every end-to-end run, so the validated tree contained it and the proposed release does not. Targeted suites with it: 371 passed, 1 known failure, 1 skipped.
  2. **Uncommitted Phase 2 security and architecture work** (`Q_Gaudrail_phase2`, 174 entries): about 70% of its added lines already exist in the candidate; SDK auth/permissions, response notifiers and transport, log redaction and JWT rotation tests, and 26 new files do not. Its own report does not claim completion. Not verified here.
  3. **Research:** the paper and E1–E7 workspace (`Q_Gaudrail_research`, not a git repository), the E1–E5 experiment folder, the fusion/rule-engine investigation, the Phase 2 quantum verification report, and older master documentation (three files not in the candidate).
- Inclusion does not change activation: the classical `campaign_model_v2` stays the default; the quantum model is opt-in; HYD uses the providers the loaded model has and reports `qsvm: not_available` otherwise; missing PennyLane or Aer is reported, not substituted; no hardware execution or quantum advantage is claimed.
- Decide O-A and O-B before publishing, because both change what the release contains.

## 6. Not done, on purpose
No change to `.env`, the live server, any model artifact, or the Detection and Historical Analytics UI; no new experiments or quantum development; no full regression run; no staging, commit or push.
