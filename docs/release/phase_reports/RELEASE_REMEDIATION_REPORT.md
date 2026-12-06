# Q-Guardian release remediation: final report (Tasks 1-7)

Branch `release/main-candidate`, worktree `D:\Projects\Quantum\Q_Gaudrail_main_candidate`.
Nothing has been pushed, merged or published.

I implemented Tasks 1-6, so every result below is the implementer's own and is **not independent verification**.
This report is evidence for OpenCode to check. **A passing test run is not a statement of production readiness.**

Verdict vocabulary: **PASS** (executed, met the gate), **FAIL** (executed, did not meet the gate), **BLOCKED** (could not execute, cause stated), **NOT RUN** (not attempted).
Evidence labels: Source verified / Unit tested / Integration tested / Runtime browser tested / Not tested.

## 0. Final verdict

**PASS WITH LIMITATIONS: READY FOR INDEPENDENT VERIFICATION. Not a release-readiness declaration.**

What that means, without softening:

- **All test gates pass.** 5770 passed, 0 failed, 9 skipped, 5 xfailed, coverage 86.79% against the 80% gate (section 3).
- **Three of the project's own CI gates are RED:** `ruff check src/ tests/` (183 findings), `ruff format --check src/ tests/` (17 files) and `mypy src/q_guardian/` (151 errors). They are **FAIL, not pass**. They are identical to the pre-remediation baseline `a8f00dd`: Tasks 1-7 added none and removed none (section 4). The repository's `ci.yml` runs these as required jobs, so a pull request to `main` would show those jobs failing unless the owner fixes or waives them. This needs an owner decision before any merge or release.
- **Other documented CI gates not run:** Docker build (BLOCKED, no daemon), Gitleaks (NOT RUN, not installed), `pip-audit` of the dev environment (NOT RUN), Python 3.12 and 3.13 test matrix (NOT RUN, only 3.14 is available).
- No critical security defect was found in the flows exercised. Two security-relevant limitations should be decided by the owner before release (sections 6 and 9).

## 1. Repository state

| Item | Value |
|---|---|
| Branch / HEAD | `release/main-candidate` / `ce38f43` (unchanged by Task 7: no code or test changes) |
| Working tree | clean for tracked files. Untracked and left alone: `MONGODB_DIAGNOSTIC_REPORT.md`, `UI_AUDIT_REVERIFICATION_REPORT.md`, `UI_END_TO_END_AUDIT_REPORT.md`, `test_mongodb_data/` (a MongoDB data directory created in the worktree by another process during this session; a `mongod` using it is still listening on 27018 and was not touched) |
| `RELEASE_REMEDIATION_REPORT.md` | this file, untracked (commit decision left to the owner) |
| Stash | `stash@{0}` "pre-replay 35 original modifications" present, not applied |
| Backup patch | `Q_Gaudrail_recovery\main_candidate_35_files.patch` SHA-256 `20E37254...7C17`, matches |
| Worktrees `Q_Gaudrail_recovery_wt`, `Q_Gaudrail_integration_wt` and the other registered worktrees | unchanged |
| History | no commit rewritten, reset, rebased or amended; ancestry of all six task commits below verified with `git merge-base --is-ancestor` |
| Distance from `main` | merge-base `179e3a8`; the branch is 671 files, +132,077/-2,479 lines ahead of it (the whole unified release candidate) |

## 2. Tasks and commits

| Task | Commit | Content |
|---|---|---|
| (pre) | `a8f00dd` | Ruff and typing cleanup, committed as the baseline for this effort |
| 2 | `1a81bcc` | Settings and Datasets report failed requests instead of showing empty data |
| 1 | `ec409ac` | Threat Monitoring no longer invents severities or hides truncation |
| 3 | `6c9cfa8` | ML status reports config, registration, load, providers and last execution independently |
| 4 | `effa5eb` | Fusion strategies: report which are real and which one scans use |
| 5 | `914dec0` | API Keys view for administrators (create, rotate, revoke, one-time secret) |
| 6 | `ce38f43` | Flaky policy test fix: leak-check canary cannot collide with a random rule id, plus a deterministic regression test (tests only) |
| 7 | none | Quality gates only; no repository file changed |

Correction owed for `6c9cfa8`: its message says "all 13" backend tests fail on the old code; only 11 were measured. The commit cannot be amended.

## 3. Quality gates: commands and results

All run from the candidate worktree with `PYTHONPATH=<candidate>\src` and `q_guardian.__file__` asserted to be inside it (the editable install points at a different checkout). `python -I` was never used. Commands are the ones in `.github/workflows/ci.yml`, `Makefile` and `pyproject.toml`. The tooling is ruff 0.16.0, mypy 2.3.0, pytest 9.1.1 on Python 3.14.6.

| # | Gate | Command | Result |
|---|---|---|---|
| G1 | Ruff lint, whole tree | `ruff check src/ tests/` | **FAIL**: 183 findings (127 in `src/`, 56 in `tests/`) |
| G2 | Ruff format | `ruff format --check src/ tests/` | **FAIL**: 17 files would be reformatted, 727 already formatted |
| G3 | Mypy (strict, documented scope) | `mypy src/q_guardian/` | **FAIL**: 151 errors in 9 files (429 source files checked) |
| G4 | DB init as in CI | `python scripts/ci_init_db.py` | PASS: "Test database initialized successfully" (isolated Mongo) |
| G5 | Full suite + coverage gate (run A) | `pytest tests/ -c pytest-ci.ini --tb=short -q --cov=q_guardian --cov-report=term --cov-fail-under=80` with system Python | **PASS**: 5713 passed, 66 skipped, 5 xfailed, 0 failed; coverage 86.55% |
| G6 | Same, every optional dependency and Mongo on 27017 (run B) | same command, in a throwaway venv with `qiskit-aer 0.18.4`, `pennylane 0.45.1`, `pennylane-lightning 0.45.0` | **PASS**: 5770 passed, 9 skipped, 5 xfailed, 0 failed; coverage **86.79%** (gate 80%) |
| G7 | Security suite, route inventory, deployment, observability, response, frontend | included in G5 and G6, per-area table below | PASS |
| G8 | Security metrics report as in CI | `python -m scripts.qa.security_report` | PASS (exit 0); see 3b |
| G9 | Model-bundle tests, strict release mode | `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1 pytest -m requires_model_bundle tests` | PASS: 40 passed |
| G10 | Dependency audit, runtime requirements | `pip-audit -r requirements.txt --strict` | PASS: "No known vulnerabilities found" |
| G11 | Package build and validation | `python -m build` from a clean `git archive HEAD` export, then `python -m scripts.packaging.validate` | PASS: sdist and wheel built; "All validations passed"; wheel includes the new UI assets (`api_keys.js`, `quantum.js`, `threats.js`) |
| G12 | Secret scan (Gitleaks) | CI uses Gitleaks | **NOT RUN**: not installed. Substitute: regex scan of the diff (section 7); not equivalent |
| G13 | Docker image build | CI builds the image | **BLOCKED**: Docker CLI present, no daemon answered `docker info` |
| G14 | `pip-audit --strict` of the dev environment | second audit step in CI | NOT RUN |
| G15 | Python 3.12 and 3.13 matrix | CI test matrix | NOT RUN: only 3.14.6 is installed; `requires-python` is `>=3.12`, and ruff/mypy target 3.12 |

Run B per-area results (from the junit file):

| Area | Passed | Failed | Skipped | Xfailed |
|---|---|---|---|---|
| unit | 3350 | 0 | 3 | 0 |
| integration | 821 | 0 | 6 | 5 |
| observability | 703 | 0 | 0 | 0 |
| security | 305 | 0 | 0 | 0 |
| response | 305 | 0 | 0 | 0 |
| frontend (Node fake-DOM harness, not a browser) | 145 | 0 | 0 | 0 |
| e2e | 133 | 0 | 0 | 0 |
| deployment | 8 | 0 | 0 | 0 |
| **Total** | **5770** | **0** | **9** | **5** |

Notes on the test numbers:

- Run A and run B each collect 5784 tests (5713+66+5 and 5770+9+5).
- **Why run A has 57 more skips:** 14 tests hardcode `mongodb://localhost:27017`, the port of the stopped Windows service, so they skip when nothing listens there; 43 need `qiskit_aer` or `pennylane`, which are not installed in the system interpreter. Run B supplied both. Counting the 14 Mongo tests directly: the seven files that contain them (56 tests) all passed with no skip when a throwaway Mongo listened on 27017.
- The 85 tests in `test_pennylane_backend.py`, `test_pennylane_scientific.py`, `test_qiskit_backend_adapter.py` and `test_scan_backend_selection.py` all pass with the libraries installed (0 skipped).
- `requirements-quantum.txt` states that Python 3.14 with these packages is **not claimed** as tested. Run B is the first evidence for that combination here, using the pinned `qiskit-aer`, `pennylane` and `pennylane-lightning` versions but `qiskit 2.5.0` rather than the pinned 2.6.3. It is evidence, not a support statement.
- Test failures at HEAD: **none**, so there are no regressions, environment failures or defects to classify in the executed suite. A full baseline test run was not repeated; with zero failures at HEAD it would add nothing.
- Earlier, with no Mongo, 53 integration/frontend tests failed identically on the baseline (503 / `DATABASE_ERROR`). With a live isolated Mongo they pass: 948 passed, 24 skipped, 5 xfailed, 0 failed (Task 6).

### 3b. Security metrics report (G8)
Rules-only pipeline, corpus of 65 prompts, regenerated from `ce38f43`: TP=32, FN=7, FP=3, TN=23; precision 0.9143, recall 0.8205, F1 0.8649, accuracy 0.8462, false-positive rate 0.1154, false-negative rate 0.1795; 7 known gaps. The tracked `docs/qa/security_metrics.{json,md}` are stale (commit `705f034`, version 1.1.0): the script rewrote them, and I **restored them to HEAD** so the working tree stays clean. The regenerated copies are in the session scratchpad. **Roughly 18% of the attack corpus is missed and 11.5% of benign prompts are flagged:** this is a measured limitation of the shipped rules-only detector, not a defect introduced here.

## 4. Baseline comparison

Baseline revisions: `a8f00dd` (immediately before Task 1) and `234e383` (before the lint cleanup), each checked out as a disposable worktree outside the repository, since removed. Same commands and the same tool versions as HEAD.

| Gate | `234e383` | `a8f00dd` | HEAD `ce38f43` | Verdict |
|---|---|---|---|---|
| `ruff check src/ tests/` | 303 | 183 | 183 | HEAD vs `a8f00dd`: **identical**. Same findings by file and rule (multiset diff empty); zero new, zero fixed |
| of which `src/` | not split | 127 | 127 | the "127 pre-existing findings" **remain**, unchanged |
| `ruff format --check` | 42 files | 17 | 17 | identical set of files |
| `mypy src/q_guardian/` | not run | 151 in 9 files | 151 in 9 files | identical by file and error code |

So all three failing gates are **pre-existing**, not introduced by Tasks 1-7. They are still failing gates.

Composition of the 183 ruff findings: F401=42, F821=32, E501=22, N803=22, F841=16, N806=11, I001=10, F811=5, RUF022=5, W292=4, RUF043=4, B023=2, TC001=2, and one each of RUF015, B017, SIM910, F601, RUF059, B905. The hot spots are `src/q_guardian/datasets/experiments.py` (85), `src/q_guardian/quantum/benchmarking.py` (29), `src/q_guardian/datasets/statistics.py` (9), and 12 in `tests/unit/test_cli_dataset_auth.py`.

**The 32 F821 (undefined name) findings are real defects, not style.** All are in `datasets/experiments.py`: `tracemalloc` (15), `results` (6), `math`, `asyncio`, `SVC` and the `CICIDS2017Config`, `UNSWNB15Config` and `ToNIoTConfig` classes, so those functions would raise `NameError` if called. Nothing in `src/`, `scripts/` or `tests/` imports that module, so the defect is latent and unreachable from the API or console. `datasets/statistics.py:94` has a repeated dictionary key (F601). The 151 mypy errors are concentrated in the same two files (91 and 40), including 32 `name-defined`.

Files touched by Tasks 1-6 contribute no ruff finding and no mypy error (the multisets match the baseline exactly).

## 5. Skipped and expected-failure tests

Reasons come from the `reason=` strings and skip calls in the tests; every skip and xfail carries a stated reason. Counts are from run A (66 skips, 5 xfails); the "Run B" column says whether the skip disappears with the dependencies available.

| Count | Tests | Why skipped | Category | Documented | Run B | Blocks release? |
|---|---|---|---|---|---|---|
| 33 | `test_pennylane_backend.py`, `test_pennylane_scientific.py`, `test_scan_backend_selection.py::pennylane` | `pennylane` not installed | Missing optional dependency | Yes (reason, `requirements-quantum.txt`) | run, pass | No. They pass with the library installed |
| 10 | `test_qiskit_backend_adapter.py` (7), `test_scan_backend_selection.py` (3) | `qiskit_aer` not installed | Missing optional dependency | Yes | run, pass | No. They pass with the library installed |
| 14 | `test_api_key_repository`, `test_phase5_independent_verification` (10), `test_phase7_history_utc`, `test_phase7_production_secret_boundary`, `test_history_persistence` | no MongoDB on `localhost:27017` (hardcoded) | Environment | Yes | run, pass | No. All pass with Mongo on 27017 |
| 6 | `phase3/test_sdk_api_integration.py` (6 methods with body `pass`) | "No API client exists in SDK yet - future work" | **Obsolete test.** The reason is now false: `src/q_guardian/sdk/client.py` provides `QGuardianAPIClient` with auth, a typed error hierarchy and retry/backoff, and `tests/integration/test_phase5_sdk_client.py` tests it | Reason is stale | still skipped | No, but the placeholders should be deleted or replaced. I did not remove them, as instructed |
| 3 | `test_evaluation_pipeline.py` (2), `test_f21_deserialization.py` (1) | symlinks unavailable without Developer Mode/admin on Windows; a permission shim is a no-op on Windows | Platform limitation | Yes | still skipped | No. They should run on Linux CI, which this host cannot confirm |
| 2 | `test_auth_rbac_integration.py::TestTenantIsolation` (xfail) | "Multi-tenancy not implemented" | Unsupported functionality | Yes (Phase 7 reports) | xfail | No, provided the product does not claim tenant isolation |
| 3 | `test_response_integration.py::TestResponseIntegrationGap` (xfail) | scan path never calls `ResponseEngine`: no SIEM delivery on block, no notification on escalate, no playbook execution on quarantine | Unsupported functionality | Yes (reasons and Phase 7 reports) | xfail | No for the scan path as shipped, but see the limitation in section 6 on a documentation claim |

No skip or xfail was removed, loosened or converted. All 5 xfails still fail as expected (no XPASS).

## 6. Assessment of unresolved limitations

| # | Item | Finding | Classification |
|---|---|---|---|
| L1 | Detection view shows raw 503 errors, no Retry | Verified live (Task 6): under a 503 it shows the raw error with no Retry, unlike the Task 1-5 views. Backend fails closed, so there is no data exposure. UX inconsistency only | **Important limitation** (not a blocker) |
| L2 | Environment API key prefix disclosure | Source verified (`security/auth.py:906`): for a plaintext key in `API_KEYS` the stored display prefix is the **first 8 characters of the raw secret**. It reaches the list endpoint and now the console. Only holders of `apikey:manage` (admin) can read it. Generated `qg_` keys show `qg_` plus 5 random characters. **There is no length or strength validation on `API_KEYS`, so an environment key of 8 characters or fewer is shown in full.** The `sha256:` entry form is masked correctly. Pre-existing backend behaviour; Task 5 made it visible | **Important limitation, recommended fix before release** (mask environment-key prefixes like the `sha256:` form). Not critical: admin-only, and strong keys lose only 8 characters. Escalates to a blocker if any environment key is short. Not changed here, per scope |
| L3 | No formal audit events for key lifecycle | Source verified: create, revoke and rotate write structured log lines (`api_key_generated`, `api_key_revoked` with the acting principal) but emit **no audit-contract event**, so there is no tamper-evident or queryable record | **Important limitation**; implementing audit events is out of scope. Document it |
| L4 | Operator and service roles never driven in a real browser | Only `admin` and `analyst` were used. Both roles are covered at API level (service-role key tests in the 69-check API run; role-permission tests in the suite) | **Environment-dependent verification gap** (low risk) |
| L5 | Dataset preparation success path not tested | Would download or stage datasets; the 403 path and the form and error handling were tested live and the endpoint is unit and integration tested | **Environment-dependent verification gap** |
| L6 | `qiskit_aer` and `pennylane` not installed | Not in the system interpreter. In a throwaway venv, 85 backend tests pass and the full suite is green (run B). Never exercised in the live browser run | **Environment-dependent verification gap**, now partly closed by run B |
| L7 | No loaded ML model in the live run | `ml.active=False` is the true live state. The bundle-dependent tests (40) pass in strict mode, so the load path is integration tested, not browser tested | **Environment-dependent verification gap** |
| L8 | Detector accuracy | Rules-only corpus metrics: recall 0.82, false-positive rate 0.115 (section 3b) | **Important limitation** to state in release notes |
| L9 | Pre-existing red lint, format and type gates | Section 4; plus 32 latent `NameError`s in an unreferenced module | **Release blocker for merging through the existing CI unless the owner waives or fixes it.** Not a runtime defect on any shipped path |
| L10 | Response automation and multi-tenancy absent | xfails above. `docs/00_Project_Overview.md` still lists "Automated response / recovery / rollback playbooks" as a feature though the scan path does not call `ResponseEngine`. Console documentation (`docs/22`) states the absence is safe and documented | **Accepted out-of-scope item**, plus a documentation wording to review |
| L11 | Stale tracked metrics docs | `docs/qa/security_metrics.*` show version 1.1.0 and commit `705f034` | **Important limitation** (documentation staleness, trivial to regenerate) |
| L12 | Only Python 3.14 tested | CI matrix is 3.12 and 3.13 | **Environment-dependent verification gap** |

No item meets the bar of a **critical** blocker that would require stopping and expanding scope. L9 is a blocker only with respect to the repository's own CI policy and is the owner's call.

## 7. Repository and security review

Scope: the diff of Tasks 1-6 (`a8f00dd..HEAD`: 40 files, +4320/-264) was inspected in full by file; the whole branch (`179e3a8..HEAD`) was pattern-scanned.

| Check | Result |
|---|---|
| Secrets | No key material, tokens, private keys or credentials in the 4,250 lines added by Tasks 1-6. In the whole-branch scan the only credential-shaped strings are fixtures in redaction and security tests (`user:pass`, `svc:secret`, `svc:wired-db-password`) and placeholders in docs. Tracked `.env.example` and `.env.production.example` only. This is a regex scan, not Gitleaks (G12 NOT RUN) |
| Debug code | None added in `src/` (`print`, `breakpoint`, `pdb`, `console.log`, `debugger`, `TODO`, `FIXME`) |
| Authorization | `GET /api-keys/options` uses the same `apikey:manage` dependency with `always_enforce=True` as the other key routes, is declared before `/{key_id}`, and was confirmed live: analyst 403, anonymous 401, admin 200. Route-inventory tests pin the exact route set |
| API compatibility | Additive only: `source` field on key responses (default `managed`), `GET /api-keys/options`, `ml.last_execution`, `quantum.fusion`. Two intentional behaviour changes: `ml.active` now means "enabled and model loaded", and the fusion strategy `confidence_fusion` was renamed `confidence_based`. Both documented in the docs updated by those tasks and covered by tests |
| Unsafe defaults | None introduced. `AUTHZ_MODE=enforce` is unchanged; the console treats server answers as authoritative |
| Error handling | New UI views classify 401, 403, 5xx and network errors with Retry; confirmed in a real browser (Task 6). Exception: Detection view (L1, untouched) |
| Files outside scope | None: every file changed since `a8f00dd` is under `src/`, `tests/` or `docs/`, and each belongs to a task above |
| Accidental artifacts | Untracked `test_mongodb_data/` (another process's database files) and the three reports listed in section 1. I created none of them except this report. The CI security report rewrote two tracked files; both restored |
| History | Linear, no rewrites, six task commits present |

## 8. MongoDB verification evidence

- The Windows `MongoDB` service (27017, data under `D:\Program Files\MongoDB`) is **Stopped** and was never started or modified. Its configuration and data were not modified.
- All database-backed verification used **throwaway `mongod` instances** from the installed 9.0.8 binary, each with its own data directory in the session scratchpad and bound to 127.0.0.1: port 27019 for run A, port 27017 for run B and the 14 hardcoded-URL tests, and, in Task 6, 27018. They were stopped afterwards (no listener remained on 27017 or 27019).
- A different `mongod` on 27018 using `<worktree>\test_mongodb_data` belongs to another process; I did not start, use or stop it.
- Test database name is `q_guardian_test`, the only name the repository's test-database guard accepts. The guard refused my first attempt with a different name; I used the accepted name rather than bypassing it.
- Without any Mongo the API fails closed (503) and the suite shows 53 environment failures; with it those pass (section 3).

## 9. Live browser verification evidence

Summarised from Task 6 (full scenario tables are in Appendix A): the real app against a real Mongo, driven by HeadlessChrome 158 through agent-browser 0.43.0. 69 of 69 API checks and 24 of 24 browser scenarios passed, including a 23-route sweep with no failed request, console message or page error; Threats, Models and Quantum views; 401, 403, 5xx and network-failure handling with recovery; and the whole API Keys lifecycle (validation sends nothing, one-time secret not in storage, rotate and revoke confirmation and effect). Task 7 did **not** repeat the browser run; the code under `src/` is unchanged since it (`git diff 914dec0 -- src` is empty). Not run: operator and service roles in the browser, dataset-prepare success, a loaded ML model, quantum backends in the browser (L4 to L7).

## 10. Remaining blockers and owner decisions

1. **Decide on the red CI gates** (L9): fix, waive, or ratchet. Options for the owner: (a) fix the 183 ruff findings, run `ruff format` on 17 files and the 151 mypy errors, the large majority of which are in two modules (`datasets/experiments.py`, `quantum/benchmarking.py`); (b) delete or repair `datasets/experiments.py`, which has 32 real `NameError`s and no importers; (c) waive explicitly in writing. Nothing was changed here because the brief limited scope.
2. **Decide on L2**: mask environment-key prefixes, and/or reject short `API_KEYS` entries.
3. Confirm the **documentation caveats** (L3, L8, L10, L11) are acceptable in release notes.
4. Run the NOT RUN and BLOCKED gates somewhere that can: Gitleaks, Docker build, 3.12 and 3.13 matrix, dev-environment `pip-audit`.
5. Delete or replace the six obsolete SDK placeholder tests.

## 11. Handoff for independent OpenCode verification

- **Checkout:** `release/main-candidate` at `ce38f43`. Use `PYTHONPATH=<worktree>\src` and assert `q_guardian.__file__`; never `python -I`. Do not trust the editable install.
- **Re-run the gates exactly as `ci.yml`:** `ruff check src/ tests/` (expect 183, 127 in `src/`), `ruff format --check src/ tests/` (expect 17), `mypy src/q_guardian/` (expect 151 in 9 files), then `pytest tests/ -c pytest-ci.ini --cov=q_guardian --cov-fail-under=80`. Expect 0 failures with Mongo available; the exact skip count depends on the environment (66 without Aer/PennyLane/Mongo-on-27017, 9 with them).
- **Database:** use an isolated Mongo and the database name `q_guardian_test`. Some tests assume `localhost:27017`. Do not use the owner's production data. The service on 27017 was stopped during this work.
- **Independently confirm:** that ruff, format and mypy sets equal the baseline `a8f00dd`; that `experiments.py` really has no importer; that the 40 model-bundle tests pass with `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1`; that `GET /api-keys/options` and the key routes enforce `apikey:manage` under `AUTHZ_MODE=enforce`; the environment-key prefix behaviour (L2) with a short `API_KEYS` entry; and the six obsolete skips.
- **Not exercised by me, please cover if possible:** a loaded ML model in a live browser, operator and service roles in a browser, dataset preparation success, Python 3.12/3.13, Docker build, Gitleaks.
- **Preserve:** `stash@{0}`, the backup patch, the recovery worktrees, the three audit and diagnostic reports, and `test_mongodb_data/`.
- Nothing has been pushed or merged. Any push, merge into `main` or publish needs the owner's approval.

## 12. Cleanup performed

Throwaway `mongod` processes on 27017 and 27019 stopped; baseline worktrees removed; the session's venvs, export and logs remain only in the session scratchpad. The Windows MongoDB service is still Stopped, as found.

---

# Appendix A: Task 6 detail (live E2E verification)

## Task 6 report, as written at the end of Task 6 (its statements about Task 7 being pending are historical)

This report covers **Task 6 only**. It does not declare the release ready; Task 7 (full quality gates) has not been run.
I implemented Tasks 1-5, so these results are the implementer's own and are **not independent verification**.

Verdict vocabulary: **PASS** (executed, matched expectation), **FAIL** (executed, did not match), **BLOCKED** (could not execute, environment cause stated), **NOT RUN** (not attempted).
Evidence labels: Source verified / Unit tested / Integration tested / **Runtime browser tested** / Not tested.

### 1. Repository state

| Item | Value |
|---|---|
| Worktree / branch | `D:\Projects\Quantum\Q_Gaudrail_main_candidate` / `release/main-candidate` |
| HEAD at start of Task 6 | `914dec0` (Task 5) |
| HEAD now | `ce38f43` (one Task 6 test commit, section 6) |
| Task commits present | `ec409ac` T1, `1a81bcc` T2, `6c9cfa8` T3, `effa5eb` T4, `914dec0` T5 (all ancestors of HEAD) |
| `src/` changed by Task 6 | No: `git diff 914dec0 -- src` is empty |
| `stash@{0}` "pre-replay 35 original modifications" | present, untouched |
| Backup patch `Q_Gaudrail_recovery\main_candidate_35_files.patch` | SHA-256 `20e37254...7c17` matches the recorded value |
| Worktrees `Q_Gaudrail_recovery_raw`/`_recovery_wt`/`_integration_wt` | untouched |
| Untracked audit reports `UI_AUDIT_REVERIFICATION_REPORT.md`, `UI_END_TO_END_AUDIT_REPORT.md` | preserved, not committed |
| Untracked `MONGODB_DIAGNOSTIC_REPORT.md` (created 17:09 by someone other than this session) | left as found, not committed. It describes a "manual mongod on the test port 27018"; that process is the throwaway instance this task started (section 2) |
| Pushed / merged / published | Nothing |

No earlier commit was rewritten, reset, rebased or amended.

### 2. Live environment

| Component | Detail |
|---|---|
| App | the real application: `python -m uvicorn q_guardian.api.app:create_app --factory` on `127.0.0.1:8971`, started from the candidate worktree with `PYTHONPATH=<candidate>\src`; `q_guardian.__file__` asserted to be inside the candidate (the editable install points at a different checkout) |
| Config | `AUTHZ_MODE=enforce`, `APP_ENVIRONMENT=development`, `AUTH_USERS` (bcrypt, `admin` and `analyst`), one `API_KEYS` environment key, throwaway `SECRET_KEY` |
| Python / Node | 3.14.6 / v26.13.1 |
| Browser | HeadlessChrome 158 driven by agent-browser 0.43.0 over CDP: a real browser rendering the real console at `/ui/` (not the Node fake-DOM harness) |
| MongoDB | installed server 9.0.8. **The Windows service `MongoDB` (27017, data under `D:\Program Files\MongoDB`) is STOPPED and was not started or changed.** |

#### MongoDB handling
- Without Mongo, the app fails closed: `/health` reports `degraded` and authenticated calls return 503 "Unable to verify token revocation status". Earlier in this effort, 53 integration/frontend tests failed identically on an unmodified baseline commit (503 / `DATABASE_ERROR`), so they were recorded as environment failures, not passes.
- To exercise DB-backed flows I started a **separate throwaway `mongod`** with the installed binary: `--port 27018 --bind_ip 127.0.0.1`, its own `--dbpath` under the session scratchpad, database `q_guardian_e2e_20261205` (app) and `q_guardian_test` (test suites). No existing database, the service config or production data was read or modified. No new database software was installed.
- This is a deviation from "start the existing service": I used the existing installation with an isolated data directory and port instead of the service.
- Scenarios that needed Mongo and ran against this instance are labelled "live Mongo". Scenarios that needed Mongo to be *absent* (5xx) were produced by stopping that throwaway instance.

### 3. Scenarios

#### 3a. API layer, live app + live Mongo (69 checks, `api_e2e.py`, results in `e2e\api_results.json`): 69 PASS, 0 FAIL
Evidence label: **Integration tested** (real HTTP, real DB; no browser). Grouped:

| Area | Checks | Verdict |
|---|---|---|
| Health (database healthy) | A01 | PASS |
| Anonymous requests rejected (401) on console, api-keys, options, analysis | A02 | PASS |
| Login admin/analyst; wrong password and unknown user return the same 401 message; malformed bearer 401 | A03, A04c | PASS |
| Authorization: analyst 200 on models, 403 on api-keys list/options/create; admin 200 | A04, A04b | PASS |
| ML status facts (`enabled=True`, `active=False`, model registered but `not_loaded`), fusion reporting (`scan_strategy=weighted_voting`, `selectable_per_scan=False`, per-strategy statuses) | A05a, A05b | PASS |
| API key options, list shows environment key as `source=environment`, create (201, `qg_` prefix, managed, expiry) | A06a-c | PASS |
| Secret never in list or GET-by-id; new key authenticates; service-role key cannot read console or manage keys | A06d-h | PASS |
| Create validation: bad role, bad/empty scopes, bad `ttl_days` all 422 | A07a-f | PASS |
| Rotate: new key works, old key 401, rotated key cannot be rotated again (400 `INVALID_KEY_STATE`) | A08a-d | PASS |
| Environment key: revoke and rotate refused (400), key still authenticates | A09a-c | PASS |
| Revoke: revoked key 401, second revoke 404, unknown id 404, hidden by default, shown with `include_revoked` | A10a-f | PASS |
| Scoped admin key: narrower child allowed, scope escalation 403, outside-scope route 403 | A11 | PASS |
| Persistence: digests stored, raw key absent, environment key not persisted | A12 | PASS |
| Scan attack prompt (block, risk 0.748) and benign prompt (allow, 0.0); persisted and readable from history | A13a-d | PASS |
| 13 read endpoints return 200 (datasets, auth-status, prepared, training, reports, scans, analytics, console summary/components/configuration/observability/rules, security dashboard) | A14 | PASS |
| Refresh exchange; garbage refresh 401; logout; access and refresh tokens revoked after logout (persisted blocklist) | A15a-e | PASS |

#### 3b. Real browser (Runtime browser tested)

| # | Scenario | Procedure (agent-browser, session `task-e8bf001ed33a`) | Expected | Observed | Verdict |
|---|---|---|---|---|---|
| B1 | Login / logout | Fill form at `/ui/#/login`, click Sign in; sign out | Console loads; after logout the token no longer works | As expected; server-side revocation confirmed (A15d) | PASS |
| B2 | Route sweep, admin | `location.hash` through 23 routes; read DOM, console, page errors, network after each | Each route renders, no failed request | 23/23 rendered, 0 error states, 0 non-2xx requests, 0 console messages, 0 page errors | PASS |
| B3 | Threats | Open `#/threats` | Real scan data, honest truncation | Real data; ">200" truncation notice shown and accurate; no invented severities | PASS |
| B4 | Models / ML status | Open `#/models` | Shows enabled/registered/loaded separately | Matches API (`active=False`, model not loaded); no claim of an active model | PASS |
| B5 | Quantum fusion | Open `#/quantum` | Strategy table with status and "Used by scans" | Weighted voting marked used; others labelled interface-only/implemented; not selectable | PASS |
| B6 | Authorization in the UI (analyst) | Sign in as `analyst`, open `#/api_keys` | Permission denied, no form, no Retry, no empty list | "Permission denied (HTTP 403)", no create form, no Retry, no list | PASS |
| B7 | 403 on an action (Datasets) | As analyst, click Prepare on `advbench` (role lacks `dataset:prepare`, checked in source first so no download could start) | Visible permission error, catalog intact | `POST /datasets/advbench/prepare` 403; "Could not queue preparation: Permission denied (HTTP 403)"; 11 catalog rows still rendered | PASS |
| B8 | 401 / expired session | Overwrite `qg.access` and `qg.refresh` with invalid values, navigate to `#/threats` | Refresh attempted, session cleared, login with return path | `GET /analysis` 401, `POST /auth/refresh` 401, tokens removed, URL `#/login?next=%23%2Fthreats`, "Session expired (HTTP 401)... Sign in again" | PASS |
| B9 | 5xx (Mongo stopped) | Stop the throwaway mongod, open Threats, Datasets, Settings, Models, Quantum, API Keys | Classified server error with Retry; no empty data presented as real | All six show a classified error state with Retry. Settings shows four classified sections (loaders run sequentially, so this appears after about 15 s) | PASS |
| B10 | Recovery after 5xx | Restart Mongo, click per-section Retry | Section recovers without reload | Recovered | PASS |
| B11 | Network failure (server stopped) | Stop uvicorn, reload views | "API unreachable" with Retry; recovers after restart | As expected, recovered | PASS |
| B12 | API Keys list | Open `#/api_keys` as admin | Keys listed without secrets; environment key labelled and has no actions | env key labelled `environment`, no Rotate/Revoke; managed keys have Rotate/Revoke; prefixes only | PASS |
| B13 | Create-form validation | Click Create key with empty form; name only; scoped mode with nothing selected | Specific message each time, **no request sent** | "Enter a name for the key." / "Enter an owner: ..." / "Select at least one permission..."; 0 POSTs | PASS |
| B14 | Create + one-time secret | Name, owner, scoped to `analysis:read`, click Create key | `POST /api-keys` 201; secret panel shown once | 201 then list refresh 200; panel shows `qg_...` (67 chars) with Copy and "I have stored it" | PASS |
| B15 | Secret exposure | After B14, inspect `sessionStorage`, `localStorage`, URL, toast, DOM | Secret only in the panel | Absent from both storages, URL and toast; exactly 1 occurrence in the DOM; console empty | PASS |
| B16 | Created key works and is scoped | `curl -H "X-API-Key: <secret>"` | `analysis:read` allowed, `scan:create` denied | `GET /analysis` 200; `POST /analysis/scan` 403 | PASS |
| B17 | Leave and return | Go to `#/dashboard`, back to `#/api_keys` | Secret gone | No secret panel; secret absent from DOM; key listed by prefix only | PASS |
| B18 | Rotate: Cancel | Click Rotate, read prompt, click Cancel | Inline prompt "a new key replaces this one, which stops working immediately"; no request | Prompt shown; Cancel sends 0 requests; old key still 200 | PASS |
| B19 | Rotate: Confirm | Rotate then Confirm rotate | `POST .../rotate` 200; new secret shown once; old key dead | 200; "Key rotated: copy the new key now"; old key 401, new key 200; new secret not in storage | PASS |
| B20 | Revoke: Cancel | Click Revoke, read prompt, Cancel | "stops working immediately" prompt; no request | As expected; key still 200 | PASS |
| B21 | Revoke: Confirm | Revoke then Confirm revoke | `POST .../revoke` 200; key dead; hidden by default | 200; toast "API key revoked"; key 401; default list shows `env-key-0, e2e-delegator, child` | PASS |
| B22 | Show revoked keys | Click "Show revoked keys" | Revoked keys listed as revoked | Both `browser-e2e-key` rows (original and rotated) and earlier test keys shown as `revoked` | PASS |
| B23 | Environment-managed key restriction | Observe `env-key-0` row; API refusal covered by A09 | No actions in UI; API refuses | No actions rendered; API 400 `INVALID_KEY_STATE` | PASS |
| B24 | Final console / network check | After the sequences above | No errors | Console empty; every `/api-keys` request 2xx except the intended 401/403/5xx cases | PASS |

#### 3c. Existing automated suites against live Mongo (Integration tested)
- `tests/integration` + `tests/frontend` against the throwaway Mongo (database name `q_guardian_test`, the only name the repo's test-database guard accepts): **948 passed, 24 skipped, 5 xfailed, 0 failed** in 157 s.
- The same suites with no Mongo had 53 failures (all 503 / `DATABASE_ERROR`, identical on baseline commit `ec409ac`). Those 53 are therefore **environment failures, now passing with a live database**, not regressions and not fixed code.
- The 24 skips and 5 xfails were not investigated individually in this task.

### 4. Not run, blocked, and limitations

| Item | Status | Reason |
|---|---|---|
| User's own MongoDB service (27017) | NOT RUN | Left stopped; an isolated instance was used instead (section 2) |
| Dataset preparation success path, training, evaluation jobs | NOT RUN | Would download or train; out of scope for these flows |
| Roles `operator` and `service` in a real browser | NOT RUN | Only `admin` and `analyst` were driven; operator/service were covered at the API level only |
| UI: create with role other than `service`, `never` expiry, rotate with changed expiry, explicit multi-scope | NOT RUN | The defaults and one scoped create were exercised |
| Browsers other than HeadlessChrome 158; mobile viewports; accessibility audit | NOT RUN | |
| Quantum backends `qiskit_aer`, `pennylane` | BLOCKED | Not installed; Quantum view reports what is actually available |
| A loaded ML model | BLOCKED | No model bundle provisioned, so `ml.active=False` is the true state and "model loaded" was not exercised |
| Load, soak and concurrency testing | NOT RUN | |

#### Findings from the live run (none changed in this task)
1. **Pre-existing, unmodified:** the Detection view shows raw, unclassified errors with no Retry under 503 (outside Tasks 1-5).
2. **Low, admin-only:** the key prefix shown for an environment key is the first 8 raw characters (`e2e-boot...`), because the backend derives it from the raw value. Pre-existing backend behaviour that the Task 5 UI now displays.
3. The console shows the "API Keys" nav item to non-admins (the UI cannot know permissions in advance); the server enforces, and B6 shows the result is a clean 403 page.
4. No audit event is written for key create/revoke/rotate (the audit contract has none); not implemented, per scope.
5. With Mongo down the whole API fails closed (503). This is the intended secure behaviour, not a defect.

No critical security or release blocker was found in the flows exercised.

### 5. Flaky test investigation

Test: `tests/unit/test_policy_failclosed.py::test_non_numeric_value_under_gt_denies_not_default_allow`

**Cause (established, from source):** `PolicyEvaluator.evaluate` writes `Rule '<rule_id>' evaluation error: <ExceptionTypeName>` into the reasoning (`policy/core/evaluator.py:88`). `rule_id` defaults to a random uuid4. The test used the value `"abc"` and asserted `"abc" not in reasoning`, so it failed whenever the random id happened to contain `abc`. The reported failure had id `cfabc683-...`. Measured rate: 0.596% over 200,000 generated ids.

**Answers to the questions asked**
- *Does the assertion test the intended behaviour?* The intent is right (the error text must not echo the offending request value) but the canary was badly chosen: `abc` is made of hex characters, so it can occur in an id.
- *Is the UUID unrelated to the bug?* Yes. It is unrelated to the value; it is simply text the reasoning legitimately contains.
- *Is there a production defect?* No. The evaluator records the exception **type name only**; it never includes the message that quotes the value. Confirmed by mutation (below).
- *Was 30 reruns enough?* No; at about 0.6% per run it was never going to be conclusive, so the cause was established from the code and measured instead.

**Change (smallest justified):** the canary is now `zq9-not-a-number`. Rule ids are hex digits plus `-`, so they can never contain `z`. A new deterministic test pins a rule id that contains `abc` and asserts that the id is echoed (the source of the collision), that the decision is still deny with the rule recorded as errored, and that neither the canary nor the exception text (`could not convert`) appears. The security assertion is unchanged in strength.

**Verification**
- `tests/unit/test_policy_failclosed.py`: 30 passed.
- Mutation: changing the evaluator to `evaluation error: {e}` makes **both** tests fail (the message `could not convert string to float: 'zq9-not-a-number'` is detected); file restored byte-identically (hash compared).
- `ruff check` and `ruff format --check` on the file: clean.

### 6. Changes and commit

| Commit | Files | Content |
|---|---|---|
| `ce38f43` `test(policy): stop the fail-closed leak check from colliding with random rule ids` | `tests/unit/test_policy_failclosed.py` (+25/-2) | Canary changed; one deterministic regression test added |

No production code changed. This report is the only other new file and is left **uncommitted** (the brief says commit only when code or tests change).

### 7. Handoff for Task 7

- Start from `release/main-candidate` @ `ce38f43`, with `PYTHONPATH=<candidate>\src` and an assert on `q_guardian.__file__`. Never use `python -I`.
- Run the DB-backed suites against an isolated Mongo, not the production service: database name must be exactly `q_guardian_test`. A throwaway instance on 27018 worked; the unit-level run with no Mongo is also valid but leaves the 53 environment failures.
- Known and pre-existing: `ruff check src/` reports 127 findings (same count on `ec409ac`); not touched.
- Correct in the final report: the Task 3 commit message `6c9cfa8` says "all 13" backend tests fail on the old code, but only 11 were measured. It cannot be amended.
- Report the 24 skipped and 5 xfailed tests in the live-Mongo run and say why, or mark them as not investigated.
- Optional follow-ups the owner may want to decide: Detection view error handling (finding 1), environment-key prefix (finding 2), audit events for key lifecycle (finding 4).
- Cleanup: the throwaway `mongod`, uvicorn on 8971 and the browser session are stopped, and the disposable `baseline_wt` worktree is removed (section 8). Nothing is left running.
- Nothing has been pushed. Any push, merge into `main` or publish needs the owner's approval.

### 8. Cleanup performed at end of Task 6
Throwaway Mongo (27018) and the app (8971) stopped (no listener on 8971, 27017 or 27018 afterwards), browser session closed, `baseline_wt` worktree removed. The `MongoDB` Windows service is still Stopped, as found; its config and data were never touched. The throwaway data directory remains in the session scratchpad.
