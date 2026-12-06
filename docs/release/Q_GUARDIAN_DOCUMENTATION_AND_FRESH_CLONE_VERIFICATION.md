# Q-Guardian: documentation reorganization and fresh-clone verification

Date 2026-12-06. **Verdict: PASS WITH LIMITATIONS** (section 14).

## 1. Repository, branch, commit

| Item | Value |
|---|---|
| Repository | `https://github.com/ssahilkhan/q-guardian.git` |
| Branch | `release/main-candidate` (fast-forward pushes only; no force push) |
| Commit verified by the fresh clone | `0e9c5b57c7b244aa36227c8621cdab7980ac0add` (equal to the remote head at clone time) |
| Starting point of this task | `1622a98f5c28e5818d7ae2124c87d16ca90d5c91` |
| `main` | untouched, still `bd008698b42bb004ec62f5a0fedcd5f47c5d458c` |
| Commit that adds this report | the commit after `0e9c5b5` (its SHA cannot be written inside the file it contains; read it with `git log -1 -- docs/release/Q_GUARDIAN_DOCUMENTATION_AND_FRESH_CLONE_VERIFICATION.md`) |

## 2. Documentation structure, before and after

Tracked files per folder (documents and the data that sits beside them), at `1622a98` and at `0e9c5b5`:

| Folder | Before | After | Note |
|---|---:|---:|---|
| repository root (documents, requirements, `.md`/`.txt`) | 26 | 10 | 16 documents moved into `docs/`; 7 `.md` files and 3 `requirements*.txt` remain |
| `docs/` (index) | 0 | 1 | new `docs/README.md` |
| `docs/architecture` | 11 | 32 | |
| `docs/guides` | 0 | 11 | |
| `docs/api` | 1 | 3 | |
| `docs/deployment` | 0 | 3 | |
| `docs/security` | 0 | 5 | |
| `docs/testing` | 0 | 4 | |
| `docs/release` | 7 | 15 | |
| `docs/audits` | 0 | 5 | |
| `docs/reference` | 0 | 5 | |
| `docs/historical` | 3 | 33 | |
| `docs/qa`, `docs/analytics`, `docs/assets`, `docs/presentations` | 7 / 2 / 1 / 1 | 7 / 2 / 1 / 1 | read by code or assets; not moved |
| `docs/archive`, `docs/notes`, `docs/paper`, `docs/research_documents` | 1 / 1 / 1 / 4 | 0 | emptied by moves (contents kept, section 3) |
| `evidence/` | 12 | 0 | moved to `research/validation/phase3_security/` |
| `research/papers` | 0 | 8 | |
| `research/validation` | 0 | 13 | 12 moved files and an index README |
| `reports/` | 40 | 41 | data directory read by the analytics service; only an explanatory `README.md` was added |
| `research/experiments`, `research/q_guardian_research_study` | 165 / 223 | 165 / 223 | untouched |

Total tracked files: 1,614 before, **1,620** after (the six new files are the five index READMEs and `DOCUMENTATION_REORGANIZATION_MAP.csv`; nothing was deleted).

## 3. Files moved and links updated

* **111 files moved** with `git mv` semantics (history preserved). The complete old-to-new list, with whether the text changed, is `docs/release/DOCUMENTATION_REORGANIZATION_MAP.csv` (90 moved unchanged, 21 had links or paths updated). Each moved document is accounted for: the set of removed paths equals the set of moved sources, and the set of added paths equals the moved targets plus the six new files.
* **Links updated:** relative Markdown links were resolved against the old location and rewritten from the new one, in the moved files and in `README.md`, `CHANGELOG.md`, `RELEASE_NOTES.md` and eight other documents. `README.md` gained a pointer to `docs/README.md` and an updated project-structure tree.
* **Text-only source-adjacent edits** (commit `0e9c5b5`, no behaviour change): runbook paths in `deploy/monitoring/prometheus-alerts.yml`, the deployment pointer in `render.yaml`, one comment in `scripts/ops/provision_model_bundle.py`, one docstring in `src/q_guardian/training/config.py`, one comment in `tests/integration/test_p29_multi_user_isolation.py`.
* **Link check** (Markdown links to files): before the move, 114 links with 28 broken; on the fresh clone, 141 links with **28 broken, none new** (the same 28, all of them in the archived `docs/historical/README_v2.0.0_previous.md`, which was already broken and is kept as written).
* Moved to `docs/historical/` documents keep the text they were written with, so their internal path mentions are historical.
* **Not rewritten on purpose:** bare document names inside tree listings in some architecture documents, and `REPOSITORY_FILE_INVENTORY.*`, which is a snapshot taken before the move.

## 4. Files kept at the root

`README.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `LICENSE`, `LICENSE_PENDING.md`, plus configuration and entry points (`pyproject.toml`, `requirements*.txt`, `Makefile`, `docker-compose*.yml`, `.env.example`, `.env.production.example`, `render.yaml`, `vercel.json`, `run.py`, `asgi.py`, `pytest-ci.ini`, and the ignore files). Nothing was moved that code reads: `reports/*/*.json`, `docs/qa/*` and `docs/output/*` stay where they are. Source code, model artifacts, datasets and configuration were not moved.

## 5. Fresh clone

* Path: `D:\QGuardianData\fresh_clone_final_verification\q-guardian`, created by `git clone --branch release/main-candidate https://github.com/ssahilkhan/q-guardian.git` into a new empty directory outside every worktree (no existing clone was overwritten).
* Checked: remote URL, branch, HEAD `0e9c5b57…` equal to the pushed commit, clean working tree, 1,620 tracked files, all 111 moved documents present, none of the old paths present, all five index READMEs present.
* Local-path dependence: the application and the tests ran from the clone with its own virtual environment, `q_guardian.__file__` inside the clone, no `PYTHONPATH`, and a `.env` created from `.env.example`. A search of tracked files outside research, reports and historical material found developer paths (for example `D:\Projects\Quantum\Q_Gaudrail`) only in documentation text, plus **one script**, `scripts/ml/leakage_check.py`, which has hard-coded `C:/Users/hp/.qguardian/benchmark/...` dataset paths. It is a developer analysis script, not part of installation, startup or the tests, and was not changed.

## 6. Python and dependencies (clone `.venv`, Python 3.13.17)

| Step | Command | Result |
|---|---|---|
| Environment A | `pip install -e ".[dev,quantum]"` | exit 0; `pip check`: No broken requirements found |
| Key versions | | qiskit 2.6.3, qiskit-aer 0.18.4, qiskit-machine-learning 0.9.1, scikit-learn 1.9.1, xgboost 3.4.1, numpy 2.5.5, scipy 1.18.1, fastapi 0.165.2, pydantic 2.14.4, pymongo 4.20.2, motor 3.7.1, uvicorn 0.55.0, joblib 1.6.0 |
| PennyLane absent in A | `import pennylane` | fails, as documented |
| Environment B | then `pip install -e ".[quantum-pennylane]"` | exit 0; `pip check` clean; pennylane 0.45.1, pennylane-lightning 0.45.0 |
| Model integrity | `python -m scripts.ops.provision_model_bundle --check` | exit 0, `verified: …campaign_model_v2\model` |
| Digests, recomputed in the clone | `campaign_model_v2` 88b17155…296f (2,309,711 B), `quantum_model_v2_phase3` a7b28a6f…a7f2 (41,853,701 B) | both equal the `.sha256` sidecar and the pinned value |

Docker Compose: `docker compose config -q` parses (exit 0). `docker compose up` was **not** run (the existing MongoDB on 27017 was not touched), and no image was built.

## 7. Backend startup and API (README command, throwaway MongoDB on 27291, port 8791)

Command from the clone: `python -m uvicorn src.q_guardian.main:app --host 127.0.0.1 --port 8791 --no-proxy-headers` (the README's uvicorn command on an isolated port). Run once in environment A and once in B, each time for the default model and for the opt-in model.

| Check | Result |
|---|---|
| Start-up | healthy in 8.1 to 8.7 s, no early exit |
| `GET /api/v1/health` | 200, `status: healthy`, `database: Connection successful` |
| `GET /api/v1/health/ready` | 200 |
| `/docs`, `/redoc`, `/openapi.json` | 200 each; 41 documented paths |
| Authentication | `POST /api/v1/auth/register` 201, `POST /api/v1/auth/login` 200 (generated test account, throwaway database); a scan without a token returns 401 |
| Secrets | the generated `SECRET_KEY` appears in no log and no response checked |
| Start-up log | no error lines on the default model; on the opt-in model the only error lines are the two expected ones for the explicit `pennylane` request when PennyLane is not installed (section 10) |

## 8. Frontend

There is no separate frontend build and no `package.json` (the console is plain HTML/CSS/JS served by the application at `/ui/`; Node is not required). Therefore no package-manager install or production build exists to run, and none was claimed.

* `/ui/` returns 200, and **all 34 assets it references** (one stylesheet, the favicon, 32 JS files) return 200.
* `node --check` passes on all 32 tracked UI JavaScript files; `node tests/frontend/analytics.test.js` passes.
* The data endpoints the console uses (`/api/v1/console/models`, `/api/v1/console/summary`, `/api/v1/analysis?limit=200`) answer 200 against the live backend.
* **Not done:** a visual browser session (rendering, clicks, screenshots). The views' logic is covered by the frontend tests in the suite, which pass.

## 9. MongoDB

A throwaway `mongod` on `127.0.0.1:27291` (data directory under the verification folder) served the application; the application's health check reported the database connected and 11 scans per run were stored and read back. For the tests, a second throwaway `mongod` ran on 27018 (the port `tests/conftest.py` pins). Both were stopped afterwards (ports checked free). The live application (8000) and live database (27117) were listening before and after, untouched. The temporary `.env` was removed after the run; `.env` is git-ignored and the clone's status stayed clean.

## 10. Functional workflows

Run in both environments (A: Qiskit, B: Qiskit and PennyLane); 11 scans per phase (modes `auto`, `ml`, `qml`, `hyd` on an injection prompt and a benign prompt, and `qml` with each explicit backend).

| Workflow | Result |
|---|---|
| Login, then scan | works; unauthenticated scan refused (401) |
| Historical analytics data | `GET /api/v1/analysis?limit=200` returned all 11 stored scans in every phase, and the decision and risk-score lists equal those returned by the scans (four of four phases) |
| Dashboard and model visibility | `/api/v1/console/summary` and `/api/v1/console/models` answer 200; the model list shows the three bundles, which is registered, which is `trained_with_quantum`, and for every scan backend `execution_kind: simulated`, `is_hardware: false` |
| Default model (`campaign_model_v2`) | providers rule-engine, isolation-forest, random-forest, xgboost; `auto` and `ml` run as `ml`, fulfilled; `qml` not fulfilled (`qml_not_available`, nothing substituted); `hyd` degrades to `ml` and reports `ml_quantum_not_available`; the injection prompt is `block`, the benign prompt `allow` |
| Opt-in model (`QGUARDIAN_MODEL_LABEL=quantum_model_v2_phase3/model`) | loaded; `auto` runs as `hyd`; `ml`, `qml`, `hyd` fulfilled; the `qsvm` provider contributed on `local-simulator` |
| Explicit `qiskit-aer` (opt-in model) | fulfilled, `qsvm` on `qiskit-aer` (both environments) |
| Explicit `pennylane` (opt-in model) | environment A: not fulfilled, `quantum_backend_unavailable`, `qsvm: failed`, nothing substituted. Environment B: fulfilled, `qsvm` on `pennylane` |
| Quantum | simulator only; no hardware used; no quantum advantage is claimed (the README gives the holdout AUROCs: classical 0.923, QSVM 0.725, hybrid 0.921) |

Notes on the probes: `/api/v1/auth/me`, `/api/v1/config`, `/api/v1/analysis/summary` and `/api/v1/health/live` answered 404 because those paths do not exist in the application (they are not among the 41 documented paths); they were guesses in the check script, not failures.

## 11. Tests (clone, environment B, Python 3.13.17)

Command: `PYTHONPATH=src SECRET_KEY=<test value> python -m pytest tests -o addopts="" -q -p no:cacheprovider`, with a throwaway `mongod` on 27018.

| Result | Count |
|---|---:|
| passed | **5,901** |
| failed | **2** |
| skipped | 24 |
| xfailed | 5 |
| time | 467 s |

* **Failures (2, both pre-existing; both fail identically on the base commit `bd00869`; a test double lacks `count_total`):** `tests/integration/test_scan_backend_selection.py::TestApi::test_models_endpoint_lists_selectable_backends_and_summary_counts_runs` and `tests/integration/test_unified_inference_modes.py::TestApiContract::test_summary_counts_come_from_the_stored_scans`. **New failures: none.**
* **Skips (24):** 14 skip because they probe for a MongoDB that is not reachable where they look (12 "MongoDB is unavailable", 1 "MongoDB not reachable", 1 "requires a running MongoDB server"; the throwaway database ran on 27018 only); 6 "No API client exists in SDK yet"; 3 are Windows or symlink limits; 1 needs the absent `quantum_model_v1`. The five xfails are marked `xfail` in the suite.
* This equals the result of the earlier fresh-clone run at `58a5a8b` (5,901 passed, 2 failed, 24 skipped, 5 xfailed); the changes since are documentation moves and text-only edits. The Qiskit-only environment A was not re-run in full for this task (earlier result at `58a5a8b`: 5,866 passed, 2 failed, 59 skipped, 5 xfailed); in this task environment A was checked by the runtime workflows above.
* **Lint and types (documented commands):** `ruff check src tests` reports 218 findings (183 on the base commit); `mypy src/q_guardian` reports 155 errors in 12 files (153 in 10 files on the base commit; the added ones are import diagnostics for PennyLane, which has no type stubs, when PennyLane is installed). Neither tool is clean on the base commit or on the release. 32 undefined-name findings and 92 mypy errors are in `src/q_guardian/datasets/experiments.py`, which is unchanged since the base commit and imported by nothing in the repository. Not fixed (not a release blocker, not part of this task).

## 12. Known failures and limitations

* The 2 pre-existing test failures (section 11).
* No visual browser session was run; there is no frontend build to run.
* `docker compose up` and an image build were not run; `docker compose config` only.
* Python 3.12 and 3.14 were not re-tested here; the full suite was run on 3.13.17 only. Environment A (Qiskit only) ran the runtime workflows but not the full suite in this task.
* Integration tests need a MongoDB on port 27018 (documented in the README); without it, scan tests that persist history fail with 503, and 14 tests skip.
* The Quantum page's "Backend capability" line is built from the older backend registry and omits PennyLane (the scan-backend list is correct).
* 28 Markdown links were already broken before this task (mostly in the archived v2.0.0 README) and were left as they were.
* `scripts/ml/leakage_check.py` contains developer-specific dataset paths; `src/q_guardian/datasets/experiments.py` is dead code with undefined names; `ruff` and `mypy` are not clean (section 11).
* Carried forward from the earlier release report: the deferred work O-B, four root reports that are unpublished, QSVM scores that depend on the sampling seed, dataset licences not checked, and a pattern-based (not exhaustive) secret scan. The access token in `D:\Projects\Quantum\GitHub pat.txt` still needs to be revoked by its owner.

## 13. Fixes and their commits

| Commit | Type | Content |
|---|---|---|
| `10d5e07` | documentation | reorganized documentation into topic folders (111 files moved, links updated, five index READMEs, the move map) |
| `0e9c5b5` | text only | comments and configuration text point at the new documentation paths |
| this report's commit | documentation | adds this file |

No release blocker was found in the build and runtime verification, so **no source or behaviour change was made** in this task and no regression test was added.

## 14. Verdict

**PASS WITH LIMITATIONS.** The fresh clone from GitHub at `0e9c5b5` installs, passes `pip check`, starts with the documented command, serves `/docs` and `/ui/` with every referenced asset, connects to MongoDB, verifies and loads both model bundles against their pinned digests, runs ML, QML and HYD correctly on the default and opt-in models (with honest unavailable-backend reporting and no substitution, simulator only), and passes the whole test suite except the two known pre-existing failures. The limitations are listed in section 12; none of them was found to block a new developer from cloning, installing and running Q-Guardian.
