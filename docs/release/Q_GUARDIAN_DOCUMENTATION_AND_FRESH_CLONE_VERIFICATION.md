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
* **Lint and types (documented commands):** `ruff check src tests` reports 218 findings (183 on the base commit); `mypy src/q_guardian` reports 155 errors in 12 files (153 in 10 files on the base commit; **correction (section 15):** the two added errors were not PennyLane diagnostics, as first written here, but an untyped `scipy.stats` import in `quantum/preprocessing.py` and a `str | None` assignment in `security/pipeline.py`; both are fixed in section 15). Neither tool is clean on the base commit or on the release. 32 undefined-name findings and 92 mypy errors are in `src/q_guardian/datasets/experiments.py`, which is unchanged since the base commit and imported by nothing in the repository. Not fixed (not a release blocker, not part of this task).

## 12. Known failures and limitations

* The 2 pre-existing test failures (section 11).
* No visual browser session was run; there is no frontend build to run.
* `docker compose up` and an image build were not run; `docker compose config` only.
* **Superseded by section 15:** this verification ran on Windows only and the suite on Python 3.13.17 only; it therefore missed a Linux-only model checksum failure (section 15). Python 3.12 and 3.14 were not re-tested in this section; section 15 adds Linux runs on 3.12 and 3.13. Environment A (Qiskit only) ran the runtime workflows but not the full suite in this task.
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

**PASS WITH LIMITATIONS.** The fresh clone from GitHub at `0e9c5b5` installs, passes `pip check`, starts with the documented command, serves `/docs` and `/ui/` with every referenced asset, connects to MongoDB, verifies and loads both model bundles against their pinned digests, runs ML, QML and HYD correctly on the default and opt-in models (with honest unavailable-backend reporting and no substitution, simulator only), and passes the whole test suite except the two known pre-existing failures. The limitations are listed in section 12; none of them was found to block a new developer from cloning, installing and running Q-Guardian. **Update (section 15):** the Windows-only verification above missed a Linux-only model checksum failure and two new lint/type findings that CI found on pull request #13; they are fixed in `b022f6e` and `278a181` and re-verified on Linux, so the verdict stays PASS WITH LIMITATIONS only for the fixed commits, not for `4e2c953`.


## 15. Corrections and remediation after CI review of PR #13

GitHub Actions on pull request #13 (`4e2c953`) found three problems that this report's Windows-only verification had not. They are fixed on the same branch in two commits, `b022f6e` (model bytes) and `278a181` (lint and types). Nothing was merged and `main` is unchanged (`bd00869`).

### 15.1 Linux model checksum failure (`b022f6e`)

* **Cause.** The repository had no `.gitattributes`. On Windows `core.autocrlf=true` checks the JSON files out with CRLF line endings, and the pinned SHA-256 digests (`scripts/ops/provision_model_bundle.py`, `ARTIFACT_CHECKSUMS.sha256`) were computed over those CRLF bytes, but Git stored the files as LF blobs. A Linux checkout therefore hashed differently (campaign `params.json`: `2ac71c96…` instead of the pinned `eabca7c5…`), so `provision_model_bundle --check` and `test_pinned_digests_match_the_files_and_the_sidecar` failed. The same applied to four JSON files of the quantum bundle.
* **Canonical bytes (decision).** The original, digest-verified bytes are canonical, so **no digest or sidecar was changed**. `.gitattributes` marks `artifacts/campaign_model_v2/**` and `artifacts/quantum_model_v2_phase3/**` as `-text` (no conversion on any platform) and the five affected JSON files were committed with their original CRLF bytes. The parsed JSON is identical to before; no model parameter was changed and nothing was retrained. The `.joblib` files were never converted.
* **Guard.** `tests/unit/test_bundle_byte_integrity.py` (3 tests) fails if the `-text` rule is lost, if a quantum bundle file stops matching `ARTIFACT_CHECKSUMS.sha256`, or if the index and the work tree differ in line endings for any bundle file.
* **Evidence (fresh checkouts, `core.autocrlf` unset on Linux).**

| Check | Linux, `4e2c953` (before) | Linux, fix branch (Python 3.12 and 3.13) | Windows, fresh clone of fix branch |
|---|---|---|---|
| campaign `params.json` SHA-256 | `2ac71c96…` (wrong) | `eabca7c583682ed6d5adfeef35d1b89af12a4dcaff9e2f37340bebe3b6e2ecb3` | same |
| `provision_model_bundle --check` | exit 1 ("does not match the pinned …") | exit 0, "verified" | exit 0 |
| `sha256sum -c ARTIFACT_CHECKSUMS.sha256` (quantum bundle) | exit 1, 4 files FAILED | exit 0, 6 of 6 OK | 6 of 6 match |
| `.joblib` against its sidecar | match | match (`88b17155…296f`, `a7b28a6f…a7f2`) | match |
| `git ls-files --eol` | not applicable | all bundle files `attr/-text`, index = work tree | same |

Linux runs used Debian 13 containers with `python:3.12` and `python:3.13`, a fresh `git clone` of the branch, and the CI environment variables. Logs are kept in `D:\QGuardianData\fix_work\evidence\`.

### 15.2 Lint and type errors introduced by the release (`278a181`)

Compared as (file, rule, message) multisets with the base commit, Ruff and mypy as CI runs them (unpinned; version 0.17.6 reproduced the CI counts exactly).

| Tool | `main` (`bd00869`) | PR #13 before (`4e2c953`) | After (`278a181`), Linux | New findings |
|---|---:|---:|---:|---:|
| `ruff check src/ tests/` | 183 | 218 | **183** | 0 |
| `mypy src/q_guardian/` | 151 | 153 | **151** | 0 |

No rule was suppressed and no suppression was added; two unused entries in existing `noqa` comments (`PT011`, `BLE001`) were removed. No configuration or baseline was changed. Mypy: the two new errors were an untyped `scipy.stats` import in `quantum/preprocessing.py` (replaced by a NumPy `_rankdata` with the same tie and NaN behaviour as `scipy.stats.rankdata`, covered by a new test that compares it with scipy) and a `str | None` value assigned to a `str` variable in `security/pipeline.py` (variable renamed). This corrects section 11, which attributed the two mypy errors to PennyLane.
`ruff format --check` lists 22 files on the fix branch (17 on `main`); the formatter is not a CI gate and was not changed.

### 15.3 Tests

| Environment | Result |
|---|---|
| Windows, Python 3.13, fix branch, full suite | 5,919 passed, 2 failed, 10 skipped, 5 xfailed |
| **Linux, Python 3.12**, fix branch, CI command (`pytest tests/ -c pytest-ci.ini --cov=q_guardian --cov-fail-under=80`), MongoDB on 27018 | 5,581 passed, **2 failed**, 346 skipped, 5 xfailed; coverage 86.25% (limit 80%) |
| **Linux, Python 3.13**, same command | 5,580 passed, **3 failed**, 346 skipped, 5 xfailed; coverage 86.25% |

* The skip count is high on Linux because only the `dev` extras were installed there (Qiskit and PennyLane tests skip); the Windows environment had both quantum extras.
* **Remaining failures, all inherited (fail identically on `bd00869`):** `test_models_endpoint_lists_selectable_backends_and_summary_counts_runs` and `test_summary_counts_come_from_the_stored_scans` (a test double without `count_total`; Python 3.12 and 3.13, Windows and Linux), and on Linux with Python 3.13 only `tests/unit/test_evaluation_pipeline.py::TestPickleCompatShim::test_pickle_compat_replaces_windows_path_on_posix` (Python 3.13's `pathlib` refuses to instantiate `WindowsPath` on POSIX; reproduced on `bd00869`). The checksum test now passes. No new failure was introduced.

### 15.4 The 68 failures CI reported on Python 3.12

CI run 47655316361 reported 68 failures. One was the checksum test above (new, fixed). The other 67 were the CI job's MongoDB service (port 27017) not matching the port the tests pin (27018): scan tests that persist history received 503 and the dependent tests failed with `KeyError` and assertion errors, including the seven that had not been traced. These are infrastructure failures, not regressions: the same 67 test IDs, run on `bd00869` with a reachable database, give 2 failures (the inherited pair above) and 65 passes, and on the fix branch the same tests pass. The CI repair is a separate pull request (#14: MongoDB port, `fail-fast: false` so one Python version no longer cancels the other, and `pull-requests: read` for the Gitleaks action); its own CI run executed the secret scan, reached the database and completed both Python versions.

### 15.5 Limits of this verification

* Linux evidence is from Docker containers (Debian 13, Python 3.12.16 and 3.13.18) with the `dev` extras; macOS was not tested. Python 3.14 was not tested.
* The Secret Scan on PR #13 itself remains inconclusive until pull request #14 is merged (its workflow change is what lets the Gitleaks action run on pull requests); this report does not claim PR #13 has passed secret scanning.
* UI changes edited in the shared working directory by another tool (`analytics.js`, `datasets.js`, `security.js`, an audit report) are uncommitted and are not part of these fixes.
