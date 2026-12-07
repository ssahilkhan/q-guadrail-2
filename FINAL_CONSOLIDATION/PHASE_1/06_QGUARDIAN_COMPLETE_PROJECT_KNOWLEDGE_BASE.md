# 06 — Q-Guardian Complete Project Knowledge Base

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Prepared:** 2026-12-07

This is the synthesized single-source knowledge base. It consolidates the master document, architecture docs, release reports, and research findings. "Verified" = backed by a read report/test; "Documented" = present in docs but not independently re-run in Phase 1.

---

## 1. What Q-Guardian is

A **hybrid quantum–classical framework for runtime security of autonomous AI agents** — a prompt-injection / jailbreak detection and response system. It ingests prompts, runs a layered detector, fuses signals, decides (allow / review / block), and can invoke response actions, all behind a policy/RBAC/audit layer, packaged as a Python library and a FastAPI server with a web console.

- **Codename in research docs:** Q-Gaudrail / Q-Guardian.
- **Current framing (master doc, 2026-12-05):** **v2.0.0 Research / Supervised Pilot** — *not* production-certified.
- **Canonical branch:** `release/v2.0.0-publication` @ `e1c4c8c5…`.

---

## 2. Design philosophy

1. **Rules-first / defense-in-depth:** deterministic rules are the backbone; ML and quantum are auxiliary.
2. **Fail-safe over fail-open at the design level, but current code fails open** on missing/corrupt model (documented defect to be aware of).
3. **Provenance & no-substitution:** a hardware backend request never silently degrades to a simulator; results carry backend provenance.
4. **Least privilege:** endpoint permissions are explicit; admin-only capabilities are catalogued deliberately.
5. **Honest reporting:** negative results (no quantum advantage, ML's small contribution) are documented rather than hidden.

---

## 3. Architecture (documented modules)

From `docs/architecture/06…21_*` and `Q_GUARDIAN_CURRENT_ARCHITECTURE.md`:

| # | Module | Responsibility |
|---|---|---|
| 1 | **Detection** | rules engine, classical ML detectors, quantum detector |
| 2 | **Fusion** | combine detector signals (Bayesian fusion, 6 strategies documented) |
| 3 | **Policy / Risk** | decision policy, risk scoring, thresholds |
| 4 | **Response / Recovery** | notification + action responders (modular) |
| 5 | **Core infrastructure** | config, logging, events/hooks |
| 6 | **Plugin / SDK** | plugin system, SDK client |
| 7 | **API / Server** | FastAPI v1 endpoints |
| 8 | **UI** | web console (dashboard, quantum views) |
| 9 | **Data / DB** | MongoDB persistence, models, migrations |
| 10 | **Observability / Ops** | metrics, health, operations guide |
| + | **Quantum subsystem** | backends (local sim, Qiskit runtime, PennyLane), kernels, VQC, benchmarking |
| + | **ML pipeline** | embeddings, training, benchmarking, calibration |

---

## 4. Detection and decision pipeline

**Flow (documented):** prompt → preprocessing/embedding → rules + ML + (optional) quantum kernel scores → fusion → policy decision (`allow` / `review` / `block`) + risk score → response (optional) → audit log.

Key verified behaviors (research, not marketing):

- **Rules dominate the decision.** Decision is reconstructed from the findings list alone (`decision.py:58-110`).
- **ML cannot independently flag or block**; it changes only **2/100** and **22/510** decisions; **0 newly flagged** in the headline set.
- **Classical path:** zero false positives on 100 unseen prompts but **~70% attacks allowed** (as validated) and **fails open**.
- **Length confound:** benign prompts tend to be shorter, malicious longer (corrected direction).
- **External generalization:** fused detector ~**0.93** in-domain → ~**0.78** on JBB; default-threshold **FPR 0.42**; validation-threshold transfer **FPR 0.70**; tuned operating point **FPR 0.125 / F1 0.671**.

---

## 5. Quantum subsystem

- **Backends:** `LocalSimulatorBackend` (default), `QiskitRuntimeBackend` (IBM API; token via `SecretManager` grant `quantum.runtime`), `PennyLaneBackend`.
- **`BackendManager`:** selects backend; **never substitutes a simulator for requested hardware** (explicit `BackendNotAvailableError`).
- **Models/kernels:** QSVM (PSD-validated kernels, C param, SV pruning), composite kernels, amplitude encoding, VQC (multiclass, 5 optimizers, early stopping), benchmarking (7 models, ROC/PR-AUC, CI, multi-seed), noise models (4).
- **Verified (QV-5, 2026-12-02):** 513/513 quantum tests; PSD/unitarity/symmetry checks; **simulator only**; **no quantum advantage claimed**.
- **Research verdict (multiple studies):** **no** predictive, computational, or genuine advantage; QSVM ≈/below classical; product-state kernel has an **exact classical closed form**; 23×/140× slower.
- **Hardware:** IBM provider integration implemented and unit-verified; **no physical QPU execution** (report 03).

---

## 6. ML subsystem

- Classical detectors (scikit-learn / XGBoost via `hybrid_evaluator.joblib`; docs reference RandomForest and XGBoost).
- **Training pipeline** (`21_Training_Pipeline_Documentation.md`), **embedding pipeline** (`20_Embedding_Pipeline.md`), **benchmarking** (`19_Benchmark_Platform_Documentation.md`).
- **Calibration** and threshold sweep artifacts exist (`artifacts/experiments/calibration/`).
- **Caveats:** deployed model hash `5c1cc2dfbc97…a2c709` matches **none** of 12 recorded training runs → provenance unproven; ML contribution to decisions is negligible; fail-open.

---

## 7. Policy, RBAC, audit, secrets

- **Auth:** `AuthenticationService` reads `AUTH_USERS` through `SecretManager` (`ChainMap(os.environ, dotenv_values(".env"))`).
- **RBAC:** `AuthorizationService.DEFAULT_ROLE_PERMISSIONS` with roles `admin ("*")`, `operator`, `analyst`, `service`; declarable `PERMISSIONS` derived in `security/http_auth.py`. Admin-only permissions (e.g. `apikey:manage`, `quantum:hardware:manage`) are added explicitly.
- **Secrets:** `SecretManager` with env + dotenv providers; quantum token via grant `quantum.runtime`.
- **Audit:** F08 audit contract; default-deny authorization (Phase 3).
- **Known caveat:** SDK authorization is **report-only by default**; Phase 2 enterprise authz is **deferred/unmerged**.

---

## 8. API, UI, SDK

- **API:** FastAPI v1 (`src/q_guardian/api/v1/...`), endpoint reference in `docs/api/`; IBM quantum endpoints under `api/v1/endpoints/ibm_quantum.py`.
- **UI:** web console (`ui/static/`), views incl. `ibm_quantum_dashboard.js`, `quantum.js`, `settings.js`; `docs/guides/21_Web_Console_UI.md`.
- **SDK:** client (`sdk/guardian.py`); Phase-2 SDK auth/authz/permissions partly absent (deferred).

---

## 9. Deployment and operations

- **Packaging:** core library + opt-in extras (`api`, `db`, `ml`, `ml-xgboost`, `datasets`, `quantum`, `quantum-pennylane`, `quantum-all`, `langgraph`, `all`, `dev`). Wheel + sdist built and installed in fresh venvs (Phase 5.1).
- **Deployment:** `docker-compose.yml`, `docker-compose.prod.yml`, `docker/`, `render.yaml`, `vercel.json`; MongoDB persistence; `deploy/monitoring/` Prometheus config + alerts.
- **Ops:** health, metrics, operations-guide; load-test scripts in `scripts/loadtest/`.
- **Caveat:** Phase 6 accepts **placeholder secrets** (P7-D2, High); horizontal scaling / OTel tracing / drift detection **not implemented**.

---

## 10. Capability status matrix

| Capability | Status | Evidence |
|---|---|---|
| Rules-based prompt detection | **Implemented** | master, tests |
| Classical ML detection | **Implemented** | model artifacts, reports |
| Fusion (documented 6 strategies) | **Implemented (doc)** | README/master (CHANGELOG stale) |
| Decision policy / risk score | **Implemented** | decision.py, master |
| Response/recovery modules | **Implemented (modular)** | architecture 16 |
| Response wired to scan path | **Partial / not end-to-end** | master "not done" |
| Policy/RBAC/audit | **Implemented** | Phase 3 |
| Default-deny authz | **Implemented** | Phase 3 |
| Multi-tenancy / OPA / Cedar | **Not implemented** | master "not done" |
| Secret management + grants | **Implemented** | secret_management |
| Web console / UI | **Implemented** | UI docs/audits |
| SDK | **Partial** (auth/authz/report-only) | deferred work |
| Quantum simulator backends | **Implemented** | QV-5 |
| Qiskit runtime backend (API) | **Implemented, unit-verified** | IBM report |
| Physical QPU execution | **Not done** | IBM report |
| Quantum advantage | **Not demonstrated** | research verdicts |
| Embeddings / training / benchmark pipeline | **Implemented** | architecture 19/20/21 |
| Calibration / threshold tuning | **Implemented** (unstable OOD) | calibration artifacts |
| Horizontal scaling / OTel / drift | **Not implemented** | master "not done" |
| Packaging (wheel/sdist/extras) | **Done** | Phase 5.1 |
| Independent end-to-end verification | **Failed** | Phase 7 |
| Enterprise authz (Phase 2) | **Deferred** | DEFERRED_AND_HELD_WORK |

---

## 11. Key numbers (with scope)

| Metric | Value | Scope/source |
|---|---|---|
| Fused detector AUC/F1 (in-domain) | ~0.931 | paper/master |
| Fused detector external (JBB) | ~0.783 | paper |
| External FPR (default threshold) | 0.42 | research |
| External FPR (validation threshold) | 0.70 (transfer failure) | research |
| Guarded operating point | FPR 0.125 / F1 0.671 | research |
| QSVM AUC (single split, 5-qubit) | 0.730 (CI 0.709–0.750) | paper/master |
| QSVM AUC (E-series) | 0.593 ± 0.046 | E1–E5 |
| JBB AUC (quantum) | 0.507 (≈chance) | research |
| ML decision changes | 2/100, 22/510 | ML audit |
| Attacks allowed (classical smoke) | ~70% | classical validation |
| Unit tests (IBM final) | 3,385 passed / 49 skipped / 0 fail | IBM report |
| Quantum tests (QV-5) | 513/513 | QV-5 |
| Full suite (Phase 7) | ~4,864 | Phase 7 (FAIL) |
| Physical QPU jobs | **0** | IBM report |

---

## 12. Constraints and operating assumptions

- **Research/supervised-pilot status**, not production-certified.
- **No hardware quantum execution** and **no quantum advantage** — quantum is a research/optional path.
- **Out-of-domain reliability is weak** (threshold transfer, FPR instability).
- **ML is auxiliary**; rules drive decisions; **fails open**.
- **Datasets not redistributed**; licence unverified; single external corpus (JBB).
- **Phase-2 enterprise security not in release**; SDK authz partial.
- **Test counts are scope-bound**; README badge stale.
- **Documentation has known conflicts** (report 05).

---

## 13. Canonical references

- Capability/honesty: `docs/Q_GUARDIAN_MASTER_DOCUMENTATION.md`
- Quantum design: `docs/QUANTUM_BACKEND_ARCHITECTURE.md`
- Integrated verdict: `docs/PHASE7_FINAL_VERIFICATION_REPORT.md` (**FAIL**)
- Packaging: `docs/release/phase_reports/PHASE5_1_RELEASE_CLOSURE_REPORT.md`
- IBM status: `docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md`
- Deferred/held: `docs/release/DEFERRED_AND_HELD_WORK.md`
- Research: `research/q_guardian_research_study/*/EXPERIMENTAL_FINDINGS.md` + `VERDICTS.md`
- Paper: `research/papers/Q-Guardian_Paper.md`
