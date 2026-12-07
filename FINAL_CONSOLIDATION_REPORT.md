# FINAL_CONSOLIDATION_REPORT

Authoritative folder: `D:\Projects\Quantum\Q_Gaudrail_main_candidate` (branch `release/v2.0.0-publication`, HEAD `e1c4c8c` plus an uncommitted working tree).
Status: **PASS WITH LIMITATIONS**. Full suite 5981 passed / 0 failed (see `FINAL_TEST_RESULTS.md`). Component-by-component status is in `FINAL_INTEGRATION_MANIFEST.csv`.

## 1. What this folder now is

One coherent Q-Guardian: FastAPI backend, hybrid classical–quantum evaluator, quantum framework, Quantum Lab API and UI, research artifacts, and an installable package (`q-guardian` 2.0.0, wheel + sdist in `dist/`).

## 2. What was done in this pass

| Area | Result |
|---|---|
| G-11 safe model loading | Rebuilt and working. It uses a sha256 sidecar, a trusted-hash allowlist (packaged `security/trusted_artifacts.txt`, an env file, and the process-local list on write), and a restricted joblib unpickler with a class allowlist. A malicious pickle is blocked even when its hash is trusted. This fixed the broken classical/hybrid inference (`ml_model_integrity_failed`, then `ml_model_load_failed`). |
| G-04 per-user history | Preserved. Foreign records return 404; admin sees all. Verified live and in tests. |
| Quantum Lab | New `/api/v1/quantum/*` API (overview, circuit build/run, compare, experiments, documents) and UI views. It runs the local simulator, Qiskit Aer or PennyLane only, caps qubits and shots, and labels every result with provenance. Hardware and unknown backends are refused with 409. |
| Hybrid comparison | `compare` scores one prompt with classical-only, quantum-only and hybrid fusion, reports latency, and states the caveat that the simulator result is not a hardware or advantage claim. |
| IBM | Kept as an optional extra (`quantum-ibm`) behind its own endpoints and dashboard. Fixed a JS syntax error, removed invalid `measure` gates and added `U.flashMessage`. No QPU job was submitted. |
| Frontend | A dark "quantum" theme, applied as a pure CSS-variable override file, plus a new Quantum nav group. A reversible local checkpoint exists: branch `checkpoint/ui-before-redesign` (nothing pushed). Revert by removing the `theme-quantum.css` link in `index.html`, or `git checkout checkpoint/ui-before-redesign -- src/q_guardian/ui/static`. |
| Packaging | `pyproject.toml` extras: api, db, ml, ml-xgboost, datasets, quantum, quantum-ibm, quantum-pennylane, quantum-all, langgraph, all, dev. Package data includes the G-11 manifest. Clean-venv install verified. |
| Preserved research | Phase 2 SDK guard/response port kept under `research/preserved/phase2_sdk_response/` with a README. It failed its own tests (90 of 137), so it was **not** wired in. Dev scratch scripts moved to `research/preserved/dev_scratch/`. |
| Docs | `QUICKSTART.md`, a README Quantum Lab section, and `docs/RESEARCH_QUESTIONS.md`. |

## 3. Honest quantum findings

- No quantum advantage is demonstrated. Hybrid minus classical fusion on the 226-prompt public set is +0.0012 ROC-AUC (95% CI [−0.004, +0.008]). QSVM is 0.043 AUC worse than an RBF-SVM on the same features, in 10 of 10 seeds.
- The shipped QSVM circuit is a product state, so its ideal kernel has a classical closed form.
- All quantum numbers are simulator results. There is no QPU evidence anywhere in the repo.
- Cost: the hybrid configuration trains about 140× slower (103.8 s vs 0.77 s) and scans about 23× slower (360 ms vs 15.6 ms), with a 23.8 MB vs 1.5 MB checkpoint.
- The answers to the five research questions, with file paths for each figure, are in `docs/RESEARCH_QUESTIONS.md`. In short:
  1. Rules plus ML beats rules alone on prompt injection, but fusion adds little over the best single ML model. Agent attacks were not measured.
  2. No measurable quantum benefit.
  3. The costs are above. CPU percent was not measured, so none is claimed.
  4. Only prompts are screened. Tool-call and sensitive-data detection is absent (tracking, policy and redaction exist).
  5. AgentDojo and ASB were not run.

## 4. Not integrated, and why

| Item | Reason |
|---|---|
| Phase 2 SDK guard/response | Fails its own tests; preserved as research. |
| CI repair (`ci/repair-pr-checks`) | A separate branch; merging it needs an owner decision. |
| Real IBM QPU evidence | None exists; hardware jobs were forbidden. |
| Ground-truth labels / `benchmark_v1` | None exist. |
| AgentDojo / Agent Security Bench results | None exist; the harness is out of scope. |
| QuantumDevTOOL | Excluded by instruction. |

## 5. Limitations and open decisions

- **Nothing is committed or pushed.** The work is an uncommitted working tree on `release/v2.0.0-publication`, apart from the local UI checkpoint branch. Committing, pushing, tagging and PyPI publication are owner decisions. The package is not on PyPI.
- Model bundles are not inside the wheel. A bare install reports ML unavailable until bundles are provisioned under `artifacts/`.
- The F21/G-11 allowlist covers the six shipped digests. A retrained model must be added to the manifest or the trusted-hash env file.
- External generalisation is weak (fusion F1 0.038 on the frozen JBB set). The in-house numbers show mechanism, not field performance.
- Ports 8000, 27017 and 27117 and all credentials, DB config and ports were left unchanged. The test server and test Mongo have been stopped.

## 6. Reproduce

```
python -m venv .venv && .venv\Scripts\pip install -e ".[all]"
set PYTHONPATH=src & set SECRET_KEY=test-secret-key-for-ci-only
pytest tests          # needs a mongod on 127.0.0.1:27018
python -m build       # dist/q_guardian-2.0.0*
```
