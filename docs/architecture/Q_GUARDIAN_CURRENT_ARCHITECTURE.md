# Q-Guardian — current architecture, defaults and operations (release)

Status: **current**. Written 2026-12-06 from the release code and its validation (`docs/release/FINAL_END_TO_END_INTEGRATION_VALIDATION.md`, `docs/release/FINAL_Q_GUARDIAN_RELEASE_REPORT.md`). Older descriptions are archived in `docs/historical/` with a banner; do not use those for operations.

What this document does not claim: no quantum hardware execution, no quantum advantage, no production-readiness verdict beyond the validation reports. All quantum execution is classical simulation.

## 1. What runs by default

| Item | Default | How to change |
|---|---|---|
| Scan model | `artifacts/campaign_model_v2/model`: **classical** ensemble (rule-engine, isolation-forest, random-forest, xgboost), no quantum provider | `QGUARDIAN_MODEL_LABEL=<artifact>/model` in the process environment, then **restart** (the model loads at start-up) |
| Quantum model | **Not active.** `artifacts/quantum_model_v2_phase3/model` ships with the release and is opt-in | `QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model`, restart. Roll back by unsetting it and restarting |
| Fusion | `weighted_voting` over the providers that actually contribute | not selectable per scan |
| Authorization | `AUTHZ_MODE=enforce`; production refuses any other value and refuses placeholder, example or weak signing secrets | `config/settings.py` |
| Artifact root | `artifacts/` | `QGUARDIAN_ARTIFACTS_DIR` |

An unsafe `QGUARDIAN_MODEL_LABEL` (for example containing `..`, a drive letter or an absolute path) falls back to the default. A valid label whose bundle is missing or corrupted makes ML **unavailable** for that process rather than substituting another model. `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1` makes a missing bundle fail the test suite instead of skipping.

Inclusion in the release is not activation: the quantum model, PennyLane support and the research material are present, but the running service behaves as a classical detector until the label is changed.

## 2. Scan request path

```
Browser SPA (/ui/)  ──HTTP──▶  FastAPI app  (src/q_guardian/main.py → create_app, prefix /api/v1)
                                 auth (JWT; AUTH_USERS holds password hashes only; roles admin/operator/analyst/service)
                                 api/v1/endpoints/analysis.py      POST /analysis/scan,  GET /analysis, GET /analysis/{id}
                                 api/services/analysis.py          AnalysisService.scan
                                   ├─ ml/plugin.py → security/pipeline.py   (normalise, validate, rule engine, feature extraction)
                                   ├─ ml/detectors/hybrid_evaluator.py      (artifact_label(); integrity-checked load)
                                   │    └─ evaluation/pipeline.py HybridEvaluator
                                   │         providers: rule-engine, isolation-forest, random-forest, xgboost, qsvm (quantum model only)
                                   │         qsvm → quantum/preprocessing.py → feature map → SWAP-test kernel → simulator backend
                                   │         explicit backend → evaluation/scan_backends.py (seed inherited from the model backend)
                                   │         fusion weighted_voting; ModeReport requested/executed/fulfilled
                                   ├─ policy engine (can only escalate a decision)
                                   └─ AnalysisHistoryRepository.add() → MongoDB collection analysis_history
```

Scan request fields: `prompt`, `mode` = `auto | ml | qml | hyd`, `quantum_backend` = `auto | local-simulator | qiskit-aer | pennylane`.

## 3. Modes, providers and honest degradation

* `ml` runs the classical providers. `qml` runs only the quantum provider. `hyd` fuses all providers present. `auto` chooses `hyd` when a quantum provider is loaded, otherwise `ml`.
* Every response reports what was requested, what executed and whether it was fulfilled, and each provider's state: `contributed`, `failed`, `not_requested` or `not_available`.
* **With the default (classical) model:** `ml` and `auto` are fulfilled. `qml` is reported unavailable (`ml_quantum_not_available`). `hyd` runs the four classical providers, reports `qsvm: not_available`, executes as `ml` and is marked **degraded**.
* **With the opt-in quantum model:** `auto`→`hyd`, `ml`, `qml` and `hyd` are fulfilled; the contract marks quantum participation as simulated (`is_hardware=false`).
* An explicit `quantum_backend` is honoured or reported unavailable; it is never replaced by another backend.

## 4. Models and artifacts

| Artifact | Role | Integrity |
|---|---|---|
| `campaign_model_v2` | Default, classical. 2.3 MB. Model card and provenance note beside it | joblib SHA-256 `88b17155…296f`, pinned in `scripts/ops/provision_model_bundle.py` and a `.sha256` sidecar |
| `quantum_model_v2_phase3` | Opt-in quantum model. 41.9 MB. QSVM on 5 features, 2048 shots, simulator seed 42 | joblib SHA-256 `a7b28a6f…a7f2`, sidecar, `ARTIFACT_CHECKSUMS.sha256` |
| `training_xgboost_fix` | Earlier classical bundle, kept for the "before" measurements | sidecar |

The bundles are pickles. Load only through `HybridEvaluator.load_state(..., require_integrity=True)`; the sidecar detects corruption of the file, not authenticity. `python -m scripts.ops.provision_model_bundle --check` verifies the pinned bundle; `--source <trusted dir>` restores it.

**Held outside the release:** the candidate's own `artifacts/quantum_model_v2` (a different model with no evaluation record) and `artifacts/quantum_model_v1`; see `docs/release/DEFERRED_AND_HELD_WORK.md`.

## 5. Scientific limits that apply to every quantum statement

* Holdout evidence (520 prompts, `research/experiments/quantum_integration_phase3/`): classical baseline AUROC 0.923 [0.901, 0.945]; QSVM v2 0.725 [0.681, 0.768]; hybrid v2 0.921 [0.898, 0.943]. The hybrid is not better than the classical baseline (difference −0.002, interval −0.006 to +0.002). AUROC is not accuracy.
* **Sampling variability.** The quantum kernel is estimated from 2048 shots. A fixed seed makes a score reproducible; it does **not** make it accurate. One prompt scored between 0.072 and 0.579 across six seeds, and the published confidence intervals reflect prompt sampling only, not seed variance. Qiskit Aer, PennyLane and the local simulator draw different random streams, so their scores differ for the same prompt by sampling noise.
* A scan that truly times out (budget 20 s) leaves its kernel job on a shared background loop, which can delay later quantum scans until it ends.

## 6. Optional dependencies

| Need | Install | Notes |
|---|---|---|
| Core service and classical ML | `pip install -e ".[ml,ml-xgboost,datasets]"` (tests: `.[dev]`) | |
| Qiskit and Aer scans | `pip install -e ".[quantum]"` | explicit `qiskit-aer` needs this |
| **PennyLane scans (optional)** | `pip install -e ".[quantum-pennylane]"`, or everything with `".[quantum-all]"` | `.[quantum]` alone does **not** install PennyLane |

If an SDK is missing, a request for it is reported as unavailable (`quantum_backend_unavailable`); nothing is substituted. See `README.md` section 7 for the verification status of PennyLane in a clean installation.

## 7. Frontend

Static SPA at `/ui/` (`src/q_guardian/ui/static/`). Pages relevant to detection: Dashboard (`dashboard.js`), Detection (`detection.js`), Historical Analytics (`historical.js`, newest 200 stored scans), Quantum Intelligence (`quantum_intelligence.js`, research metrics, live participation, run-inference panel), Models (`models.js`). 27 view files in total. The UI shows what the API returned and what MongoDB stored; scores are rounded to 4 decimals in the API.

## 8. Operations quick reference

```
cp .env.example .env            # set SECRET_KEY, AUTH_USERS (password hashes), MONGODB_URL, MONGODB_DATABASE
uvicorn src.q_guardian.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```
Database backups: `scripts/ops/mongodb_backup.py`, `mongodb_restore.py`. Deployment: `docker/Dockerfile`, `docker-compose.yml`, `docker-compose.prod.yml`, `render.yaml`, `deploy/`, and `docs/deployment/operations-guide.md`, `docs/deployment/11_Deployment_Guide.md`.

## 9. Known limitations (release)

* Simulator only; the Aer and PennyLane paths are slower than the local simulator (about 5–7 s and 2–5 s per new prompt) and differ in score by sampling noise.
* Six pre-existing test failures remain (see the release report); the full suite was not re-run for this release.
* Retraining either model was not repeated; integrity rests on the pinned digests.
* Work deferred from this release (uncommitted Phase 2 security work) is documented in `docs/release/DEFERRED_AND_HELD_WORK.md`.
* Research material under `research/q_guardian_research_study/` is a draft-stage study on a different code snapshot; do not combine its numbers with the release evidence.

## 10. Where things are documented

Current: this file, `README.md`, `docs/deployment/operations-guide.md`, `docs/release/`, `FINAL_*.md`, `research/experiments/quantum_integration_phase3/` (evidence, coverage matrix, inventory), `artifacts/*/MODEL_CARD.md`. Historical: `docs/historical/`, the older `PHASE*_*.md` reports at the repository root, and `research/q_guardian_research_study/`.
