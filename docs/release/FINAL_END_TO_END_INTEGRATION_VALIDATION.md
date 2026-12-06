# Q-Guardian — Final End-to-End Integration and Data Accuracy Validation

Date: 2026-12-06 · Candidate: `D:\Projects\Quantum\Q_Gaudrail_main_candidate`, branch `release/main-candidate`, HEAD `bd00869` (all work uncommitted; nothing staged, committed or pushed by this task).

> **Reading guide.** Sections 1–10 are the first-pass findings and are kept as the record of what was found. Statements that the remediation has since changed are marked **[superseded, see §11]**. **Section 11 is the current status.**
Evidence: `research/experiments/quantum_integration_phase3/final_validation_evidence/` (the 39 first-pass files, unchanged, plus `remediation/` for the second run; secret-pattern scan clean). Scripts are in its `scripts/` folders.

## 0. Question and answer

> Can another developer clone the published repository, start the application, perform scans, and trust that the UI shows what the backend inferred and persisted?

**Answer: not yet, and not for the commit that is published today.**
- For the **working tree** the trust part is largely yes: for every scan I compared, the UI, API and database agreed (details below), with documented rounding.
- The **published commit `bd00869`** starts and scans correctly, but it contains none of the Phase 3 work, the dashboard fix, the quantum model artifact or the new views. A developer cloning GitHub today does not get what was validated here.
- Nothing has been published. Publication has not been approved (see §10).

### Verdict summary

| § | Section | Verdict |
|---|---|---|
| 1 | Architecture and code linkage | **PASS WITH LIMITATIONS** |
| 2 | UI score accuracy | **PARTIAL** (Dashboard, Detection, Historical pass; Quantum Intelligence fails, UI on hold) |
| 3 | End-to-end scans | **PARTIAL** (two explicit-backend defects) |
| 4 | Historical analytics | **PARTIAL** (aggregates exact; multi-day trends not exercised) |
| 5 | Model and research reconciliation | **PARTIAL** (hashes/config verified; holdout metrics not re-run here; UI block wrong) |
| 6 | Regression scope | **PARTIAL** (targeted only, as instructed; 6 known pre-existing failures) |
| 7 | Clean clone | **PARTIAL / FAIL for the intended release** (pass for `bd00869`; the release commit does not exist yet) |
| 8 | Deliverable | this document |

No section is a complete PASS, because evidence is missing or a defect is open in each. **[Verdicts above are the first pass; updated verdicts are in §11.7.]**

## 1. Architecture and code linkage — PASS WITH LIMITATIONS

Method: static audit (`scripts/linkage_audit.py`, output `linkage_audit.json`) plus a live run of the real stack.

- `index.html` references 35 local files, **0 missing**; 0 JS files on disk are unreferenced.
- 28 distinct `/api/v1/...` literals in the UI, **all match** a route in `app.openapi()` (41 paths). Note `app.routes` shows only ~9 entries because routers are mounted dynamically; the OpenAPI table is the authoritative list.
- 430 Python modules: **0 syntax errors, 0 import failures**.
- 11 modules look unreferenced: adapters `autogen`, `crewai`, `generic`, `google_adk`, `openai_agents`, `semantic_kernel`; `api.realtime`, `datasets.experiments`, `main`, `utils.env_utils`, `utils.helpers`. The adapters and `main` are entry points or optional library surface; I did not prove the rest are dead. Limitation: the "route not called by UI" heuristic is loose and I do not rely on it.

### Integration map (scan path)

```
Browser (ui/static, dependency-free SPA)
  js/api.js  api.endpoints.*  ──HTTP──▶  FastAPI app (main.py → create_app, prefix /api/v1)
                                           auth router (JWT; AUTH_USERS hash-only)
                                           api/v1/endpoints/analysis.py   POST /analysis/scan, GET /analysis[/{id}]
                                           api/services/analysis.py  AnalysisService.scan
                                             ├─ ml/plugin.py → security/pipeline.py  (normalise, validate, rules, feature extraction)
                                             ├─ ml/detectors/hybrid_evaluator.py  (artifact_label(), integrity-checked load)
                                             │    └─ evaluation/pipeline.py HybridEvaluator
                                             │         providers: rule-engine, isolation-forest, random-forest, xgboost, qsvm
                                             │         qsvm → quantum/preprocessing.py → feature_maps/angle_encoding
                                             │                → kernels/quantum_kernel → backends/simulator (seeded)
                                             │         explicit backend → evaluation/scan_backends.py with_backend()
                                             │         fusion weighted_voting; security/inference_contract.py ModeReport
                                             ├─ policy engine (only escalates)
                                             └─ AnalysisHistoryRepository.add()  → MongoDB analysis_history
  Views: Dashboard ← /console/summary; Detection ← /analysis, /analysis/{id}; Historical ← /analysis?limit=200
```

Duplicates / obsolete / confusing items found:
- Two models named `quantum_model_v2`: the candidate's own (3 files, sha `f8d2de31…`, 32 shots, **unverified**) and my verified one imported as `quantum_model_v2_phase3`. The UI lists both and the Research Metrics block describes the wrong one (§2, §5).
- `historical_analytics.js` deleted, `historical.js` added (UI work on hold, not touched here).
- `hybrid_evaluator.py` default label is `campaign_model_v2/model`, which is **untracked**. A published tree without that bundle has no default model. See §7. **[Correction: the bundle is untracked but *not* ignored; `.gitignore` already re-included it. Now packaged in the proposal, see §11.4.]**

## 2. UI score accuracy — PARTIAL

Real stack: candidate code, throwaway MongoDB 27230 (DB `q_guardian_e2e_validation`), app on 8767, UI driven with agent-browser. **No mocks.** 291 API scans, 292 stored documents (the extra one is explained in §3). The live app (8000) and live MongoDB (27117) were up before and after and never touched.

### 2.1 Comparison table

| Layer pair | Result |
|---|---|
| API response vs persisted document (291 scans) | **Exact** on decision, risk_score, processing_time_ms, is_valid, finding count, timestamp, full `inference` block, `detection` block. 0 mismatches. |
| Raw backend vs API (254 scans, fresh process, `HybridEvaluator.score_text_inference`) | ML, HYD, AUTO and default-backend QML: max abs difference **5.0e-5** (API rounds model scores to 4 decimals). Explicit `local-simulator` QML: **2 of 2 differ** (§3.3). Validity flags: 0 disagreements. |
| Detection list (first 20 rows) vs DB | 0 mismatches on decision, risk %, ML status, findings, time |
| Detection detail pages (13 representative scans) vs DB | 130 field checks, 0 mismatches after correcting my own matcher (it initially mis-flagged "no quantum provider took part") |
| Dashboard vs independent recomputation | Exact (§4) |
| Historical Analytics vs independent recomputation | Exact (§4) |

Documented rounding: model/decision scores 4 dp in API and stored; UI percentages use `Math.round(score*100)`; processing time 2 dp; timestamps to the second.

### 2.2 Meaning and units of every displayed score

| Displayed | Meaning | Unit/range |
|---|---|---|
| Decision / verdict | allow, warn, review, block from the decision engine; the policy engine can only escalate it | enum |
| **Decision risk** (list column "DECISION RISK", detail "Risk score — N%") | severity-weighted confidence of the findings | 0–1 (shown as %) |
| **Model score** (detail "MODEL SCORE", "ML N%") | weighted soft-vote threat probability over the providers that contributed | 0–1; threshold 0.5 |
| Confidence | provider agreement, **uncalibrated**, not a probability | 0–1 |
| Provider score | each provider's own 0–1 threat score | 0–1 |
| Processing time | server-side scan time | ms |
| ML status | available / degraded / unavailable for this scan | enum |
| Mode requested / executed / fulfilled | what was asked vs what actually contributed | enum, bool |

Decision risk and model score are **different quantities**: over 177 scans with a model score, they were never equal; decision risk was higher in 21 and lower in 156. The detail page labels both, so this is understandable but easy to misread on the list, where only decision risk appears.

### 2.3 Failures

- **Quantum Intelligence page (read-only inspection in the first pass) [superseded, fixed, see §11.3]:**
  - The research table is headed "REPORTED ACCURACY" but shows AUROC values (92%, 68%, 73%).
  - It attributes those to "quantum_model_v2 … 32 shots", the other model, not the verified `quantum_model_v2_phase3` (2048 shots).
  - Per-set AUROC 0.846 / 0.758 / 0.691 are not the verified numbers (my v2: 0.906 / 0.534 / 0.606).
  - "SCANS COUNTED —" and "QUANTUM CONTRIBUTED 0" disagree with the Dashboard (100). Step 4 of the chain says "unknown" while step 3 says "active". It also says "No model bundles found on disk" while listing three. I did not investigate whether this was a load-timing issue.
- Historical Analytics shows "At least two scans are needed to plot a processing-time trend" with 200 scans because all fell on one day; the wording is misleading (minor).

## 3. End-to-end scans — PARTIAL

Scenario runs: A = `quantum_model_v2_phase3/model` (ML, QML, HYD, AUTO, volume, explicit backends); B = `campaign_model_v2/model` (classical-only); C = same bundle with a corrupted checkpoint.

### 3.1 Mode matrix (from `compare_api_db.json`)

| Run | Sent mode / backend | Executed | Fulfilled | ML status | n |
|---|---|---|---|---|---|
| A | ml | ml | yes | available | 120 |
| A | qml (default backend) | qml | yes | available | 60 |
| A | hyd | hyd | yes | available | 60 |
| A | auto | hyd | yes | available | 12 |
| A | qml + local-simulator | qml | yes | available | 2 |
| A | qml + qiskit-aer | none | **no** | unavailable | 2 |
| A | qml + pennylane | none | **no** | unavailable | 2 |
| B | ml | ml | yes | available | 8 |
| B | qml | none | no | unavailable | 8 |
| B | hyd | ml | no | degraded | 8 |
| C (tampered) | ml / qml / hyd | none | no | unavailable | 9 |

Per-scan records (request, requested/executed mode, provider participation, raw output, fused output, API response, stored record, rendered page) are in `seed_results.json`, `persisted_docs.json`, `raw_vs_api.json` and `ui_text/*.raw`. Provider participation shown in the UI matches the stored per-provider state in all 13 detail pages.

### 3.2 Honest-failure behaviour (good)
- Classical-only model asked for QML → "unavailable"; asked for HYD → **degraded**, executed ML, "Degraded: asked for HYD, ran ML" with reason `ml_quantum_not_available`.
- Corrupted checkpoint → integrity failure, ML unavailable for all modes; no silent substitution.
- Explicit unusable backend is reported, never replaced by another.

### 3.3 Defects found [superseded: items 1 and 2 are fixed, see §11.1 and §11.2]
1. **Explicit `qiskit-aer` and `pennylane` QML scans time out (20 s) and fail**, although the Quantum page lists both as "available" (SDK installed). They are reported as unavailable (honest), but the mode report's `reason_codes` is empty and the detail reason is only "timed out after 20.0s". With 311 support vectors at 2048 shots these backends cannot meet the scan budget. Operational impact: 21–25 s responses.
2. **Explicit `local-simulator` is not equivalent to the default QML path.** The model's own backend is seeded (`pipeline.py:515`, `seed=self.random_state`); `with_backend()` builds `LocalSimulatorBackend` with `seed=None` (`scan_backends.py:84`). Result: same prompt, 0.8425 (default) vs 0.9714 (run A) vs 0.9887 (app D); 0.6751 vs 0.0265 vs 0.7934 for a second prompt. Within one process repeats are identical (kernel cache), but across restarts they change. I did not modify this code. Release gate: either seed the variant or document the explicit-backend path as stochastic.
3. Cold start: the first scan after startup took 6.7 s. Later scans took roughly 5–30 ms when the QSVM kernel cache was warm and 1.3–1.4 s for new prompts (200-scan slice: median 31 ms, p95 1.43 s).

### 3.4 Invalid configuration
Invalid mode, invalid backend, empty prompt, missing prompt, 200 000-character prompt: **HTTP 422**, no record created. No token, garbage token, empty bearer: **HTTP 401**. (My seeding helper automatically re-logs in on a 401, so its "invalid token" row showed 200 and stored a "hello" record. The direct probe in `d_probe.json` shows 401. That is a harness artefact, not a product defect.)

## 4. Historical analytics validation — PARTIAL

The view loads the newest 200 of the stored records and computes everything client-side; it says so on the page ("200 records retained", "do not represent database-wide history"). The Dashboard counts all stored scans (314) and breaks down only the newest 200, also labelled.

| Measure | UI | Independent MongoDB recomputation |
|---|---|---|
| Stored / loaded | 314 / 200 | 314 / 200 |
| Verdicts, newest 200 | allow 91, warn 15, review 70, block 24 | identical |
| Verdicts, all stored (Dashboard) | 158 / 26 / 93 / 37 | identical |
| Risk histogram (10 bins) | 70, 34, 4, 1, 12, 6, 34, 16, 23, 0 | identical |
| Median processing time | 31.37 ms | 31.37 ms |
| Detection rate | 47% | 47% (94/200) |
| Categories | unknown 87, jailbreak 51, system prompt leak 46, encoding 21, role manipulation 19, prompt injection 18, data exfiltration 3 | identical |
| Severity | low 45, medium 88, high 112 | identical |
| Scans with ML | 177 | 177 |
| Executed mode | none 23, qml 28, ml 77, hyd 72 | identical |
| Quantum contributed / backend | 100, local-simulator | identical |
| Mode not honoured | 31 | 31 |

Chart type: the risk-score chart is a true histogram (equal 10-point bins, counts) and suits this clearly bimodal distribution (mass at 0–20% and 60–90%, empty 90–100%). Mean latency is 629 ms against a median of 31 ms, so the median plus P95 presentation is correct for this skew.

Limitations: all test scans fall on one day, so **multi-day volume and trend behaviour were not exercised**; the data is seeded benchmark and hand-written prompts, not production traffic; "Unknown" is the largest category because ML-ensemble findings carry no attack category.

## 5. Model and research reconciliation — PARTIAL

### 5.1 Artifacts (verified now)

| Artifact | joblib bytes | sha256 (first 16) | Sidecar |
|---|---|---|---|
| `quantum_model_v1` (git-ignored) | 4,835,134 | `6a8f2694a3a49b0b` | match |
| `quantum_model_v2` (candidate's own, unverified) | 2,473,436 | `f8d2de315ccdb4fe` | match |
| `quantum_model_v2_phase3` (**verified model**) | 41,853,701 | `a7b28a6fab3b874c` | match |
| `campaign_model_v2` (default) | 2,309,711 | `88b17155ba4ea2b7` | match |
| `training_xgboost_fix` | 1,571,304 | `5c1cc2dfbc97dc82` | match |

Protected artifacts matched the pre-task checksum list when I checked earlier this session; today I re-verified only the joblib hashes and sidecars above. Full hashes: `final_validation_evidence/artifact_hashes.json`.

`quantum_model_v2_phase3` details (from `training_config.json`, preprocessing file recomputed here):
- Feature order: `special_char_count`, `entropy`, `suspicious_keyword_count`, `kw_prompt`, `punctuation_ratio` (indices 7, 4, 8, 15, 41 of 43).
- Preprocessing fingerprint `4e7615cc06fe0045c230071d5114dfeb902cfdfc63d4c0a6c80da81b955c253f`: **recomputed and matches** the recorded value.
- Angle encoding in [0, π], 5 qubits per register, SWAP-test kernel on 11 qubits, 2048 shots, simulator seed 42, `is_hardware=false`, C=10, 600 QSVM rows, Platt calibration. The kernel is classically computable in closed form.
- The loaded model in the e2e run reported `quantum_state: active`, and integrity checking is on.

### 5.2 Research results — kept distinct, AUROC not accuracy
Taken from `QUANTUM_PHASE3_VERIFICATION.md`. **I did not re-run the 520-prompt holdout in this task**, so these are carried forward, not re-verified.

| Evaluation (own 520-prompt holdout: jackhhao-test 262, deepset-test 116, own-test 142) | AUROC (95% CI) |
|---|---|
| Classical baseline | 0.923 (0.901–0.945) |
| QSVM v1 | 0.679 (0.633–0.723) |
| QSVM v2 (phase3) | 0.725 (0.681–0.768) |
| Hybrid v2 | 0.921 (0.898–0.943) |

Hybrid vs baseline: −0.002 (CI −0.006 to +0.002), i.e. no improvement. QSVM v2 vs v1: +0.046 (CI −0.007 to +0.095), not significant. On the same five angles, an exact kernel scored 0.774, RBF 0.784 and random forest 0.795. **No quantum advantage claim.** Simulator only; real hardware not demonstrated.

Separate, not combinable: OpenCode's `jackhhao-test` QSVM AUROC **0.846** is a different model on a different evaluation; my v2 on the same set scores 0.906.

Open issue: the Quantum Intelligence block mixes these (§2.3). Fix is approved but waits for your confirmation that OpenCode has finished editing the UI.

## 6. Regression scope — PARTIAL

Targeted, as instructed (full suite not re-run). Command saved in `regression_cmd.txt`; run from the candidate with `.venv`, `PYTHONPATH=src`, `MONGODB_URL=mongodb://localhost:27017`, `MONGODB_DATABASE=q_guardian_test`:

```
python -m pytest tests/unit/test_quantum_preprocessing.py tests/unit/test_quantum_preprocessing_integration.py \
  tests/unit/test_hybrid_evaluator_detector.py tests/unit/test_p0_detection_availability.py \
  tests/unit/test_artifact_path_safety.py tests/unit/test_quantum_qsvm.py tests/unit/test_qsvm_svm_fit.py \
  tests/unit/test_pennylane_backend.py tests/unit/test_pennylane_scientific.py tests/unit/test_training_artifacts.py \
  tests/integration/test_unified_inference_modes.py tests/integration/test_scan_backend_selection.py \
  tests/integration/test_p0_detection_availability_api.py tests/frontend/test_historical_analytics.py \
  tests/frontend/test_ui_dashboard_live_scans.py tests/frontend/test_ui_views_wiring.py -p no:cacheprovider -q
```

Result: **392 passed, 6 failed, 0 skipped, 187.9 s.**

| Failure | Class |
|---|---|
| `test_pennylane_scientific.py::test_circuit_wider_than_configured_backend_rejected` | pre-existing (fails in the untouched candidate) |
| `test_unified_inference_modes.py::TestApiContract::test_summary_counts_come_from_the_stored_scans` (`'_History' object has no attribute 'count_total'`) | pre-existing (test double lacks `count_total`) |
| `test_scan_backend_selection.py` ×4 (`'block' == 'review'`) | pre-existing; same area as defect 3.3.1 |

New failures caused by this work: **none observed**. Not executed: the full suite, JS-only tests (`tests/frontend/analytics.test.js`), and anything needing a real MongoDB on 27017. The 4 `scan_backend_selection` failures deserve a look, since they concern the explicit-backend behaviour found above.

## 7. Clean-clone confirmation — PARTIAL / FAIL for the intended release [first pass; §11.5 adds a simulation of the proposed contents]

Cloned `origin/main` = `bd00869` into a scratch folder, new Python 3.13.17 venv, `pip install -e ".[dev,quantum]"` → exit 0 (fastapi 0.165.2, numpy 2.5.5, scikit-learn 1.9.1, xgboost 3.4.1, qiskit 2.6.3, qiskit-aer 0.18.4, pymongo 4.20.2, motor 3.7.1, pandas 3.1.2, scipy 1.18.1).

Result for `bd00869` (throwaway MongoDB 27231, app 8768): healthy with database connected, `/ui/` loads (HTTP 200), login 200, 8 scans (auto, ml, qml, hyd × benign/attack) returned HTTP 200 and were persisted (history 8). Default model there is `training_xgboost_fix/model`; ML worked; QML reported unavailable and HYD degraded to ML, both honestly.

Why this is not a pass for the release:
- **The published commit is the old one.** `main` and `release/main-candidate` both equal `bd00869`; Phase 3, the dashboard fix, the new views and the model artifact are not on GitHub.
- **Default model gap [packaged in the proposal, §11.4].** The candidate's default is `campaign_model_v2`, which is untracked (not ignored; the first pass said ignored in error). Publishing the code change without that bundle (decision pending) leaves a fresh clone with no default model, so scans return unavailable. I could not test this because the commit does not exist; it is deduced from `.gitignore` and the default in `hybrid_evaluator.py`.
- I started the clone with a generic uvicorn launcher outside the repo (`D:\QGuardianData\scripts\run_qguardian_app.py`) and did not test the documented README start command; I also did not run the UI in a browser against the clone.
- The re-check must be repeated against the real pushed commit after publication.

## 8. Missing, disconnected or defective components (consolidated) [first pass; current list in §11.8]

1. Quantum Intelligence research block mislabels AUROC as accuracy and cites the wrong model (UI hold).
2. Quantum Intelligence live-participation panel disagrees with the Dashboard.
3. Explicit `qiskit-aer` / `pennylane` QML time out (20 s) despite "available".
4. Explicit `local-simulator` is unseeded and not equal to the default QML path.
5. Default model bundle untracked → a clean clone of the candidate would have no default model unless included.
6. Published GitHub state lacks everything validated here.
7. Six known test failures (pre-existing), including four on explicit-backend selection.
8. Historical view bounded to the newest 200 records (labelled); multi-day trends untested; "at least two scans" wording misleading on single-day data.
9. 11 possibly orphaned modules (not proven dead).

## 9. Known limitations of this validation
- Quantum execution is **simulator only**; no hardware was available or tested.
- Test traffic was seeded benchmark and hand-written prompts on a single day, on a throwaway DB; the live DB (485 records, port 27117) was deliberately not used.
- Holdout metrics were carried from the Phase 3 report, not recomputed.
- The statement that the live server on 8000 still runs `campaign_model_v2` with quantum absent comes from your assessment; I did not query that server (it needs credentials and I left it untouched).
- No new feature work, no UI edits and no full-suite run, per the instructions.

## 10. Changes and approvals (first pass) [superseded by §11.9: code changes were later approved and made]
In the first pass the task added only this report, `docs/release/FINAL_Q_GUARDIAN_RELEASE_REPORT.md` and the 39-file evidence folder, with no code changes. Nothing staged, committed or pushed.

The first pass then waited on the owner for the publication inventory, the open questions in it, and confirmation that OpenCode had finished the UI. All three have since been answered (§11).

## 11. Remediation update (2026-12-06) — current status

Scope: the four release-blocker items the owner asked to fix before publication, then a repeat of the API/database/UI consistency checks. No new features, no quantum experiments, no full regression run. Evidence: `final_validation_evidence/remediation/` (the 39 first-pass files were not modified).

### 11.1 Defect A — explicit `qiskit-aer` / `pennylane` QML timed out: FIXED
- Cause (measured): per kernel evaluation, Qiskit `transpile()` cost 143 ms (opt level 1) against 12 ms for the Aer run. The circuit uses only `cswap`, `ry`, `h` and `measure`, all Aer-native.
- Fix: `QiskitAerBackend._runs_natively()` skips `transpile()` when every operation is native to the backend; anything else, or any error probing the backend, still transpiles. Same seed gives identical counts (max |ΔP0| = 0.0).
- Timing for the 311-support-vector scan: Aer 42.87 s → 5.20 s; local-simulator 1.50 s → 1.15 s; PennyLane 3.11 s → 2.45 s (`defectA_time_before_fix.txt`, `defectA_time_after_fix.txt`).
- PennyLane's failures in the first run were collateral: the abandoned Aer job kept the shared kernel loop busy after its 20 s timeout. PennyLane alone finished in 2–5 s.
- End-to-end after the fix: explicit `qiskit-aer`, `pennylane` and `local-simulator` QML all fulfilled (3 scans each, `compare_api_db2.json`); worst client latency 6.9 s (Aer), 4.5 s (PennyLane), 1.2 s (local).

### 11.2 Defect B — explicit `local-simulator` unseeded: FIXED
- `with_backend()` (`evaluation/scan_backends.py`) now passes the model backend's seed (42) to the variant backend, and the variant cache is keyed by seed.
- Verified: explicit `local-simulator` and `pennylane` equal the default QML path exactly (same scores for the same prompts, `d_probe2.json`: `local_simulator_equals_default_same_process`, `pennylane_equals_default` both true); Aer scores were identical across two separate app starts (`d_equals_a_for_every_backend_that_ran_in_both` true) and across separate processes (`defectAB_fix_verify.txt`).
- **Limitation, stated precisely.** Seeding gives *reproducibility*, not *accuracy*. The QSVM kernel is estimated from 2048 shots, and the score for one prompt varied from 0.072 to 0.579 across seeds 42, 1, 2, 3, 4, 5 (range 0.507; two other prompts 0.276 and 0.340, `sampling_noise_seed_sensitivity.txt`). Aer scores differ from the local-simulator/PennyLane scores because the engines draw from different random streams; that is sampling noise, not a defect. The Phase 3 AUROC intervals capture prompt sampling only, not seed variance.

### 11.3 Defect C — Quantum Intelligence page: FIXED (Historical Analytics untouched)
- Research Metrics now show the verified 520-prompt values with 95% CIs (AUROC) and accuracy, recall, FPR at threshold 0.5 in separately labelled columns; the string "Reported Accuracy" is gone. Rows name their artifact. `quantum_model_v2_phase3` is the only evaluated v2; the candidate's other `quantum_model_v2` is stated to have no verified evaluation record. Per-set AUROC (0.906 / 0.534 / 0.606) are point estimates and say so. The unbacked 0.846 / 0.758 / 0.691 figures are gone. The page says that no quantum advantage is claimed and that execution is simulator-only.
- Data fixes: model list from `ml.artifacts`; participation panel from `summary.inference`, scoped to the newest 200 stored scans: **scans counted 200, quantum contributed 107, mode not honoured 25, backend refused 0** (107 = 34 qml + 73 hyd executed in `db_aggregates2.json`); step 4 of the chain reads the model status ("active"). When the summary request fails the page says "unavailable" instead of showing zeros.
- Tests: `tests/frontend/test_ui_quantum_intelligence_view.py`, 11 tests, pass.
- Historical Analytics: `historical.js` and its tests were not edited by this task (file times precede my edits); the second-run Historical page text shows 200 retained records, 44% detection rate and 38.25 ms median, equal to `db_aggregates2.json`.

### 11.4 Item D — `campaign_model_v2` packaging: DONE IN THE WORKING TREE
- Bundle: `model/hybrid_evaluator.joblib` 2,309,711 B `88b17155…296f`; `model/hybrid_evaluator.joblib.sha256`; `model/params.json` 492 B `eabca7c5…ecb3`; plus `MODEL_CARD.md` and the new `PROVENANCE_AND_VERIFICATION.md`. Total 2.3 MB, small enough to commit; `.gitignore` already re-includes it. The bundle was untracked but **not** ignored (first-pass reports said ignored in error).
- Verified: digests equal the pins in `scripts/ops/provision_model_bundle.py`, the sidecar and the card; loads through `load_state(require_integrity=True)` as a classical four-provider model with quantum absent; a copy with one appended byte is refused; scores equal the classical component of `quantum_model_v2_phase3` exactly on 65 holdout prompts.
- Model-card correction (its own traceable edit): attack share **47.6% → 47.3%** (820 of 1,733, recomputed from `scripts.qa.campaign.dataset.load_set`; the row counts were right). Card digest before `f0791049…80654bc`, after `78715a4e…2522ab0`; no model file changed.
- Missing reports: the card cites `PROMPT_INJECTION_VALIDATION_REPORT.md` and `BEFORE_AFTER_EXPERIMENT_RESULTS.md`. **Neither exists anywhere in the repository.** They were not recreated; the note records this and points to the Phase 3 holdout evaluation for measured performance (AUROC 0.923, accuracy 0.827 at 0.5, different quantities).
- Not verified: rebuilding the bundle (needs network access to the Hugging Face datasets), so bit-for-bit reproducibility is unverified; authorship and build date are not recorded.
- Test: `tests/unit/test_default_model_bundle.py`, 6 tests, pass; it fails (not skips) when the bundle is missing, altered or unloadable.

### 11.5 Second end-to-end run and clean-clone simulation
**Second run** (candidate code, new throwaway MongoDB 27230, app 8767; the live app on 8000 and live MongoDB on 27117 were up before and after and never touched):
- 294 scans returned HTTP 200 and 295 documents were stored (the extra one is the harness's "hello" probe); API response vs stored document: **0 mismatches**.
- Raw backend vs API, 255 scans (249 unique raw calls): maximum absolute difference **5.0e-5** (4-decimal API rounding), none above 5e-4. By mode: ml 120, qml 63 (max 0.0), hyd 60, auto 12.
- Mode matrix: run A (phase3) ml 120, qml 60, hyd 60, auto→hyd 12, explicit local-simulator / qiskit-aer / pennylane 3 each, all fulfilled; run B (classical-only) ml available, qml unavailable, hyd degraded→ml; run C (tampered) unavailable in all modes. Honest-failure behaviour is unchanged.
- The Historical Analytics page (200 retained, 44% detection rate, median 38.25 ms) and the Quantum Intelligence participation panel (107 contributed) agree with `db_aggregates2.json` (newest-200 verdicts block 22, review 66, allow 97, warn 15). The Dashboard and the Detection pages were verified in the first pass (§2.1) and were **not** re-driven in the second run; their code was not changed.

**Clean-clone simulation of the proposed release contents (this is a simulation, not a clone of a pushed commit):**
- Tree: `git archive HEAD` plus the INCLUDE set (144 files and one deletion; 0 hash mismatches; no excluded path present), in a venv that has qiskit-aer but not PennyLane.
- Targeted tests there (14 files): **237 passed, 2 failed, 2 skipped**. The two failures are the known `'_History' object has no attribute 'count_total'` test-double failures; the skips are `quantum_model_v1` absent and PennyLane not installed (`release_sim2_tests.txt`).
- App started with the **documented README command** (`uvicorn src.q_guardian.main:app --host 127.0.0.1 --port … --no-proxy-headers`) against a throwaway MongoDB: healthy, `/ui/` HTTP 200, login 200.
  - Default: model `campaign_model_v2/model`; auto and ml fulfilled on the classical ensemble; qml reported unavailable (`ml_quantum_not_available`) and hyd degraded to ml, honestly; explicit backends on the classical-only model reported unavailable, none substituted.
  - Opt-in `QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model`: auto→hyd, ml, qml, hyd all fulfilled; explicit `local-simulator` and `qiskit-aer` fulfilled (Aer 6.7 s); explicit `pennylane` reported `failed / quantum_backend_unavailable` because PennyLane is not installed there, not substituted.
- Harness error found and discarded: my first simulation run imported the *published* clone's package (the venv carries an editable install of it) and served `training_xgboost_fix`. It was caught because the default label was wrong, kept as `clone_check_sim_INVALID_wrong_package.json`, and rerun with `PYTHONPATH` forced to the sim tree and `q_guardian.__file__` asserted.
- Not done: browser-driven UI checks against the simulated clone; development-machine paths: none found in files this change adds or modifies; seven already-tracked files carry old paths (`docs/historical/handoffs/CONTINUE_HANDOFF.md`, `docs/release/MAIN_BRANCH_MIGRATION_PLAN.md`, `evidence/phase3/…`, `PHASE3_*` reports, `scripts/ml/leakage_check.py`) and the first-pass and remediation evidence scripts under `research/` hard-code scratch paths; they are evidence, not runtime.
- **Clean-clone readiness against the final intended release is not claimed.** It requires the release commit to exist and the check to be repeated on the pushed commit.

### 11.6 Tests (targeted, per the instruction not to re-run the full suite)
| Run | Result |
|---|---|
| New: seed + Aer-native (12), default bundle (6), Quantum Intelligence view (11) | 29 passed |
| Candidate: `test_scan_backend_selection.py` + the three new files + the Quantum Intelligence view test | 44 passed, 4 failed (pre-existing: three `…unavailable_backend…` tests assume qiskit-aer/pennylane are not installed, and `test_models_endpoint_…summary_counts_runs` hits the `count_total` test double) |
| Candidate: 16-suite targeted regression (first pass) | 392 passed, 6 failed (the 6 known; none new) |
| Release simulation (14 files, SDK-light venv) | 237 passed, 2 failed (`count_total`), 2 skipped |
No new failure attributable to this work was observed. The full suite was not run.

### 11.7 Updated section verdicts
| § | Verdict now |
|---|---|
| 1 Architecture and code linkage | PASS WITH LIMITATIONS (unchanged) |
| 2 UI score accuracy | **PASS WITH LIMITATIONS**: Dashboard and Detection passed in the first pass (not re-driven since); Historical and Quantum Intelligence verified on the second run. Limitation: one day of seeded data, one throwaway DB |
| 3 End-to-end scans | **PASS WITH LIMITATIONS** (explicit backends fulfilled; sampling noise and head-of-line blocking remain, §11.2, §11.8) |
| 4 Historical analytics | PARTIAL (aggregates exact; multi-day trends still untested) |
| 5 Model and research reconciliation | PARTIAL (hashes and config verified; holdout metrics carried forward, not recomputed; UI block now correct) |
| 6 Regression scope | PARTIAL (targeted only; 6 known failures) |
| 7 Clean clone | **PARTIAL** (simulation of the proposed contents passes; a pushed release commit does not exist, so no clone of it has been tested) |

### 11.8 Remaining limitations and blockers
1. Publication not approved; nothing staged or committed (inventory in `GITHUB_PUBLICATION_INVENTORY.md`).
2. Clean-clone check against the real pushed commit still to be done after publication.
3. QSVM scores carry sampling noise of up to about 0.5 for a single prompt at 2048 shots; the published intervals do not include it.
4. A scan that truly times out leaves its job on the shared kernel loop (head-of-line blocking); not changed.
5. `pennylane` is only in the `quantum-all` extra, not `quantum`.
6. Six known test failures (pre-existing), including tests that assume the quantum SDKs are not installed.
7. `campaign_model_v2` retraining not repeated; two cited reports do not exist.
8. Multi-day trend charts untested; hardware not demonstrated; the live server's model was not queried.
9. REVIEW groups awaiting the owner's decision (see the inventory).

### 11.9 Changes made by this task (all uncommitted)
Source: `src/q_guardian/quantum/backends/qiskit_backend.py`, `src/q_guardian/evaluation/scan_backends.py`, `src/q_guardian/ui/static/js/views/quantum_intelligence.js`. Docs: `README.md` section 14, `artifacts/campaign_model_v2/MODEL_CARD.md` (one figure) and `PROVENANCE_AND_VERIFICATION.md`, `scripts/ops/provision_model_bundle.py` (docstring only), these three reports. New tests: `tests/unit/test_scan_backend_seed_and_aer_native.py`, `tests/unit/test_default_model_bundle.py`, `tests/frontend/test_ui_quantum_intelligence_view.py`. Evidence: `final_validation_evidence/remediation/`. No model artifact, `.env`, live server or database was changed. One stray screenshot (`ui_qi.png`) written to the repository root by the browser daemon was moved, not deleted, to `final_validation_evidence/ui_text/ui_qi_before_fix.png`.

### 11.11 Coverage of the whole release (owner clarification)
See `research/experiments/quantum_integration_phase3/RELEASE_COVERAGE_MATRIX.md`. One finding changes how to read this report: **every run above used a working tree that contained the rule-engine hardening** (`security/pipeline.py` +419, `security/models.py`, related tests and metrics), which the proposed release does not include (REVIEW). The simulated clean tree in §11.5 therefore did not contain it either, so §11.5 shows that the proposed contents work, not that they behave identically to the validated tree for obfuscated prompts. Work in other worktrees (uncommitted Phase 2 security, the research workspace and paper, the E1–E5 folder) is outside the candidate and unvalidated here.

### 11.10 Corrections to earlier statements
- `campaign_model_v2` is untracked and **not** git-ignored (earlier text said ignored).
- The explicit `pennylane` unavailability in the published-clone check came from installing `.[dev,quantum]`; PennyLane is only in `quantum-all`.
- `_tok.txt` and `_mint.py`, named in the first inventory, are no longer present in the working tree (not removed by this task).
- The "invalid token returned 200" row was a seeding-helper artefact; the direct probe returned 401 (already noted in §3.4).

### 11.12 Final execution pass (2026-12-06)

The O-A integration, the final simulated tree and the app check were run after the owner's decisions; see section 0 of `docs/release/FINAL_Q_GUARDIAN_RELEASE_REPORT.md` and the files `oa_suite_release_sim5_*.txt`, `app_check_release_sim4_*.json` and `OA_REGRESSION_RESOLUTION.md` in `research/experiments/quantum_integration_phase3/final_validation_evidence/remediation/`. The app check ran on a tree that differs from the final tree only by evidence files. Nothing in section 11 above is superseded except the statement that O-A was undecided and that all work was uncommitted.

### 11.13 Fresh-clone verification (2026-12-06)

The pushed branch was cloned into a new directory and verified in two fresh environments; see `research/experiments/quantum_integration_phase3/final_validation_evidence/FRESH_CLONE_VERIFICATION.md`. It corrects the statement in 11.12 and in earlier targeted runs that all failures were baseline: four of them were stale expectations made obsolete by the O-A hardening (fixed in `58a5a8b`); two failures are pre-existing. The entire suite was run on the clone.

