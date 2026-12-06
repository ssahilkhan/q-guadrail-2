# Fresh-clone verification of the published release

Date 2026-12-06. Evidence files are in `fresh_clone/` next to this document (machine paths replaced by `<SCRATCH>` and `<HOME>`). Scripts: `fresh_clone/scripts/`.

## 1. What was cloned

| Item | Value |
|---|---|
| Source | `https://github.com/ssahilkhan/q-guardian.git`, branch `release/main-candidate` (single-branch clone into a new empty directory; not the development worktree) |
| First verified HEAD | `980bea8ffd534109446ca3e9729d5873cbd76722`, equal to the pushed commit |
| Later HEAD | `58a5a8b62d93c998322d5f15402ee84277f6fe46` (one test-only commit, section 6), fast-forwarded in the same clone |
| Working tree | clean (0 entries) at both HEADs |
| Files | 1,593 tracked; the 435-path inventory is present in full, nothing outside the base commit plus the inventory is tracked, none of the excluded or unpublished paths is tracked |
| `origin/main` | still `bd00869`, untouched |

## 2. Environments (Python 3.13.17, new venv for each, installed from the clone)

| | A. Qiskit | B. Qiskit and PennyLane |
|---|---|---|
| Command | `pip install -e ".[dev,quantum]"` | `pip install -e ".[dev,quantum-all]"` |
| Install | exit 0 | exit 0 |
| `pip check` | No broken requirements found | No broken requirements found |
| Key versions | qiskit 2.6.3, qiskit-aer 0.18.4, qiskit-machine-learning 0.9.1, scikit-learn 1.9.1, xgboost 3.4.1, numpy 2.5.5, fastapi 0.165.2, pymongo 4.20.2 | the same plus pennylane 0.45.1 |
| Imports | `q_guardian`, `qiskit`, `qiskit_aer`, `qiskit_machine_learning`, `sklearn`, `xgboost` import; `pennylane` is absent, as expected | all of those plus `pennylane` import |

Full version list: `fresh_clone/versions.txt`, `fresh_clone/install_status.txt`.

## 3. Application from the clone (isolated)

Throwaway `mongod` and application ports; the live application (8000) and live database (27117) were checked to be untouched afterwards. The application was started with `uvicorn src.q_guardian.main:app --no-proxy-headers` from the clone, with `q_guardian.__file__` asserted to be inside the clone.

| Check | Result (both environments unless stated) |
|---|---|
| Backend starts, health | yes |
| Frontend `/ui/` loads; `quantum_intelligence.js` and `historical.js` are served | 200 |
| API documentation `/docs`, `/openapi.json` | 200 |
| Authentication | login 200 with a generated test account; scan endpoints require the token |
| `provision_model_bundle --check` (integrity of `campaign_model_v2`) | exit 0, verified |
| Model digests | `campaign_model_v2` joblib `88b17155…296f`, `quantum_model_v2_phase3` joblib `a7b28a6f…a7f2`: both match the pinned values (checked in the simulated tree; `--check` and the load-time sidecar check pass in the clone) |
| Default model | `campaign_model_v2/model` loaded; `quantum_state: absent`; providers rule-engine, isolation-forest, random-forest, xgboost |
| `auto` / `ml` on the default model | executed `ml`, fulfilled |
| `qml` on the default model | not fulfilled, `qml_not_available`, no substitution |
| `hyd` on the default model | degraded to `ml`, `ml_quantum_not_available`, `qsvm: not_available` (reported, not hidden) |
| Opt-in model (`QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model`) | loaded, `quantum_state: active`; `auto`→`hyd`; `ml`, `qml`, `hyd` fulfilled; `qsvm` contributed on `local-simulator` |
| Explicit backend `qiskit-aer` | fulfilled (qsvm backend `qiskit-aer`) |
| Explicit backend `pennylane` | environment B: fulfilled (qsvm backend `pennylane`). Environment A: not fulfilled, `quantum_backend_unavailable`, qsvm `failed`, nothing substituted |
| Simulator labelling | `/api/v1/console/models` lists every scan backend with `execution_kind: simulated` and `is_hardware: false` |
| Historical results | `GET /api/v1/analysis?limit=200` returned exactly the scans made (6 of 6 on the default model, 8 of 8 on the opt-in model), with identical decision and risk-score multisets |
| Quantum Intelligence and Historical views | their data endpoints (`/api/v1/console/models`, `/console/summary`, `/analysis`) answer 200 with the values above; the views' rendering logic is covered by the frontend tests, which pass. A visual browser session was **not** run |

Files: `fresh_clone/app_check_fresh_clone_*.json`, `fresh_clone/ui_api_accuracy_fresh_clone_full_venv.json`.

**Observed inaccuracy (not fixed; no new development):** the "Backend capability" line of the Quantum and Quantum Intelligence pages is built from `quantum.capability.sdk_backends_installed`, which comes from the older backend registry and omits PennyLane (it showed `local-simulator, qiskit-aer` with PennyLane installed and working). The scan-backend list in the same payload is correct. Recorded in the README limitations.

## 4. Tests

All with `MONGODB_URL=mongodb://localhost:27018` (pinned by `tests/conftest.py`) against a throwaway `mongod`, `PYTHONPATH=src`, `-p no:cacheprovider`.

| Run | Command | Result |
|---|---|---|
| Targeted, A, at `980bea8` | `run_oa_suite.py` (43 files: security, rule engine, ML, preprocessing, quantum, backends, API, frontend, deployment) | 1,279 passed, 5 failed, 36 skipped |
| Targeted, B, at `980bea8` | same | 1,313 passed, 6 failed, 1 skipped |
| **Entire suite, A, at `980bea8`** | `pytest tests -o addopts="" -q` (`run_full_suite.py`) | 5,863 passed, 5 failed, 59 skipped, 5 xfailed (609 s) |
| **Entire suite, A, at `58a5a8b`** | same | **5,866 passed, 2 failed, 59 skipped, 5 xfailed** (455 s) |
| **Entire suite, B, at `58a5a8b`** | same | **5,901 passed, 2 failed, 24 skipped, 5 xfailed** (453 s) |

Skips are tests that need a package that is not installed (PennyLane in A), a missing optional artifact (`quantum_model_v1`) or the platform. The five xfails are marked `xfail` in the suite. The JavaScript test `tests/frontend/analytics.test.js` passed in the earlier simulated tree.

**Known pre-existing failures (2):** `tests/integration/test_scan_backend_selection.py::TestApi::test_models_endpoint_lists_selectable_backends_and_summary_counts_runs` and `tests/integration/test_unified_inference_modes.py::TestApiContract::test_summary_counts_come_from_the_stored_scans`. They fail identically on the base commit `bd00869` (a test double lacks `count_total`). They are not caused by this release and were left as they are.

## 5. A mistake in earlier reporting, found by this verification

Earlier targeted runs listed five failures as "known baseline". That was wrong for three of them plus one more that appears only with PennyLane installed. Running the same tests on the base commit `bd00869` showed they pass there. They fail with the rule-engine hardening (O-A) because behaviour changed on purpose: the rule engine alone now blocks the injection prompt that the three `test_scan_backend_selection.py` tests used (decision `block`, previously `review`), and the PennyLane backend now limits circuit width by `max_circuit_qubits` instead of the configured qubit count (what lets the 11-qubit SWAP-test kernel run), which `test_circuit_wider_than_configured_backend_rejected` contradicted. Only expectations were stale; the code behaves as intended.

## 6. The fix

Commit `58a5a8b` ("test: update four expectations made stale by the rule-engine hardening (O-A)") changes two test files and no source file. The entire suite on the clone at that commit is in section 4. This commit was made although the execution instruction for this phase listed documentation only; it follows the earlier instruction to resolve the O-A regression, and it is flagged here for that reason.

## 7. Repository and secret checks on the clone

* Tracked: no `.env` (only `.env.example` and `.env.production.example`), no MongoDB data, no virtual environment, no `quantum_model_v1`, no non-approved `quantum_model_v2`, no credential file.
* The approved model bundles are present as ordinary Git objects (largest 41,853,701 B); Git LFS is not required and no `.gitattributes` exists.
* Pattern scan of all 1,551 text files in the tracked tree and of the added lines of all 125 commits in the clone's history: **no private key, AWS, GitHub, Hugging Face or Slack token, API-key-shaped string, and no hit for the owner's identifiers** (passed in at run time).
* Pattern hits that remain, all in files that were already in the published history or are test data, none from this release's commits: example MongoDB URLs with placeholder credentials in `docs/deployment-guide.md`, `docs/security-review.md` and tests; test fixtures with token-like or JWT-shaped strings (`tests/unit/test_audit_f08.py`, `tests/integration/test_api_auth.py` and others); a bcrypt hash for a CI test user in `.github/workflows/ci.yml` (history commit `15dd50e`, the well-known example hash); JWT-shaped text inside two `pip_audit` reports; and e-mail-like strings inside third-party dataset text. These were identified by pattern and context and **not individually verified as non-secret** beyond that.
* **Limits:** pattern matching only; binary files (model pickles, images, PDFs) were not text-scanned and compressed content was not searched; history was scanned only for added text lines, with the same patterns; unusual secret formats would be missed; the credential file `D:\Projects\Quantum\GitHub pat.txt` is outside the repositories and was never opened.

## 8. Not done

A visual browser session of the Quantum Intelligence and Historical Analytics views; Python 3.12 and 3.14; any real MongoDB deployment other than a throwaway; retraining of `campaign_model_v2`; model-card verification beyond the pinned digests.
