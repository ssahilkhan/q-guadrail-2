# Phase 5A — Security Remediation Matrix (G-01 through G-11)

**Date:** 2026-12-07  
**Source:** Phase 3 `gap_register.csv` (P0/P1 findings)  
**Status:** READ-ONLY MATRIX — No code modifications. Remediation plans only.

---

## 1. Remediation Matrix Overview

| Gap ID | Severity | Title | Component | Status |
|---|---|---|---|---|
| G-01 | P0 | No real IBM hardware job evidence | IBM Quantum Integration | DOCUMENTED |
| G-02 | P0 | IBM experiment history not persisted | IBM Quantum Integration | PLANNED |
| G-03 | P0 | Undeclared dep qiskit_ibm_runtime | Dependencies / IBM Quantum | PLANNED (D-007) |
| G-04 | P0 | Global analysis-history exposure | API / Database / Auth | **CRITICAL — REMEDIATION REQUIRED** |
| G-05 | P1 | IBM dashboard U.flashMessage undefined | Frontend / IBM Dashboard | PLANNED |
| G-06 | P1 | IBM UI measure gate rejected | Frontend / IBM Dashboard | PLANNED |
| G-07 | P1 | Package-consolidation refactor incomplete | Source Code / Package Structure | PRESERVED (D-002) |
| G-08 | P1 | IBM endpoints/dashboard/test untracked | Git / IBM Integration | PROMOTION PLANNED (D-001) |
| G-09 | P1 | qv2 bundle+preprocessing unintegrated | Model Registry / Quantum | PLANNED |
| G-10 | P1 | phase2 sdk/response engine absent | SDK / Response Engine | INVESTIGATE |
| G-11 | P0 | Legacy unsafe loader reachable | Models / Security | **CRITICAL — REMEDIATION REQUIRED** |

---

## 2. Detailed Remediation Plans

### G-01: No Real IBM Hardware Job Evidence (P0)

| Field | Detail |
|---|---|
| **Component** | IBM Quantum Integration (`src/q_guardian/quantum/backends/qiskit_backend.py`, `src/q_guardian/api/v1/endpoints/ibm_quantum.py`) |
| **Evidence** | - `qiskit_ibm_runtime` NOT in any `pyproject.toml`/`requirements*.txt` (11 repos)<br>- IBM token only in local `.env` (gitignored)<br>- Docs explicitly state hardware not executed<br>- No job IDs, results, or provenance anywhere |
| **Impact** | Cannot claim QPU validation; architecture docs misrepresent capability; compliance risk if marketed as hardware-validated |
| **Proposed Remediation** | 1. Add explicit disclaimer in all IBM hardware docs: "Simulation only — no physical QPU execution performed"<br>2. Add `hardware_validated: false` flag to IBM endpoint responses<br>3. Document in architecture: "IBM Runtime code is hardware-capable but not hardware-validated"<br>4. Require separate explicit owner approval for any QPU execution |
| **Regression Test** | - Verify no docs claim hardware execution<br>- Verify IBM endpoints return `hardware_validated: false`<br>- Verify no `qiskit_ibm_runtime` job submission without approval flag |
| **Status** | **DOCUMENTED** — Phase 3 Report 14, PAPER_DRAFT.md, IBM hardware docs all confirm simulation-only |
| **Owner Decision** | D-003: No QPU execution without explicit approval |

---

### G-02: IBM Experiment History Not Persisted (P0)

| Field | Detail |
|---|---|
| **Component** | IBM Quantum Integration (`src/q_guardian/api/v1/endpoints/ibm_quantum.py`, in-memory job store) |
| **Evidence** | - Job history stored in Python dict `_store` (unbounded, in-memory)<br>- Restart loses all experiment provenance<br>- No MongoDB collection for IBM job history |
| **Impact** | Provenance lost on restart; audit trail broken; cannot reproduce IBM experiment results |
| **Proposed Remediation** | 1. Create `ibm_quantum_jobs` MongoDB collection with TTL index<br>2. Persist job metadata: job_id, backend, circuit, parameters, status, result_ref, timestamps, user_id<br>3. Add `/api/v1/ibm-quantum/jobs/history` endpoint with pagination<br>4. Implement retention policy (configurable TTL, default 90 days) |
| **Regression Test** | - Submit IBM job → restart API → verify job history persists<br>- Verify TTL cleanup works<br>- Verify cross-user isolation (user_id filter) |
| **Status** | **PLANNED** — Requires MongoDB schema change; auth must be enabled first (G-04) |
| **Dependencies** | G-04 (auth), G-03 (qiskit_ibm_runtime dep) |

---

### G-03: Undeclared Dependency qiskit_ibm_runtime (P0)

| Field | Detail |
|---|---|
| **Component** | Dependencies (`pyproject.toml`, `requirements-quantum.txt`, `requirements-runtime.txt`) |
| **Evidence** | - `qiskit_ibm_runtime` imported in `qiskit_backend.py`<br>- NOT declared in any `pyproject.toml` (11 repos checked)<br>- Clean install fails for IBM hardware path<br>- Only `qiskit` declared in `requirements-quantum.txt` |
| **Impact** | Hardware path un-installable; `ModuleNotFoundError` on clean install; CI/CD breaks |
| **Proposed Remediation** | 1. Add `qiskit-ibm-runtime` as **optional dependency** in `pyproject.toml`:<br>   ```toml<br>   [project.optional-dependencies]<br>   ibm-hardware = ["qiskit-ibm-runtime>=0.20"]<br>   ```<br>2. Add to `requirements-quantum.txt` with comment: `# Optional: IBM Quantum hardware`<br>3. Update IBM backend to gracefully handle missing dep:<br>   ```python<br>   try:<br>       from qiskit_ibm_runtime import QiskitRuntimeService<br>       HAS_IBM_RUNTIME = True<br>   except ImportError:<br>       HAS_IBM_RUNTIME = False<br>   ```<br>4. Document: `pip install -e .[ibm-hardware]` for hardware access |
| **Regression Test** | - `pip install -e .` → verify no IBM import errors<br>- `pip install -e .[ibm-hardware]` → verify IBM backend loads<br>- CI: test both install variants |
| **Status** | **PLANNED** — D-007 APPROVED with safeguards |
| **Owner Decision** | D-007: Add as optional; simulator install must work without IBM credentials |

---

### G-04: Global Analysis-History Exposure (P0) — **CRITICAL**

| Field | Detail |
|---|---|
| **Component** | API (`src/q_guardian/api/v1/endpoints/analysis.py`), Database (MongoDB `q_guardian.analysis_history`), Auth (`src/q_guardian/security/auth.py`, `src/q_guardian/security/http_auth.py`) |
| **Evidence** | - `analysis.py` list endpoint returns ALL `analysis_history` docs (no user scoping)<br>- MongoDB auth **DISABLED** on live 27017<br>- No row-level security in MongoDB<br>- Any authenticated user can read all scans from all users |
| **Impact** | **Cross-user data leakage** — users see each other's prompts, results, quantum telemetry; compliance violation (GDPR, SOC2); prompt injection examples exposed |
| **Proposed Remediation** | 1. **Enable MongoDB auth** immediately (create admin + app users)<br>2. Add `user_id` field to all `analysis_history` docs (backfill existing)<br>3. Modify `analysis.py` list endpoint: filter by `current_user.id` (admin sees all)<br>4. Add MongoDB partial index: `{user_id: 1}` for query performance<br>5. Audit all other endpoints for similar unscoped queries (api_keys, token_blocklist)<br>6. Add integration test: user A cannot read user B's history |
| **Regression Test** | - Create 2 users → user A creates scan → user B lists → verify user B sees 0 results<br>- Verify admin sees all<br>- Verify MongoDB auth enabled (connection fails without credentials) |
| **Status** | **CRITICAL — REMEDIATION REQUIRED BEFORE PHASE 5B** |
| **Dependencies** | Blocks G-02 (IBM history needs auth); Blocks production deployment |
| **Effort** | High — requires DB migration, auth enablement, endpoint changes |

---

### G-05: IBM Dashboard U.flashMessage Undefined (P1)

| Field | Detail |
|---|---|
| **Component** | Frontend (`src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`) |
| **Evidence** | - 9 call sites use `U.flashMessage()`<br>- `U` (utils) module has no `flashMessage` export<br>- Causes JavaScript errors; user feedback broken |
| **Impact** | Dashboard unusable; no user feedback on job submission/errors; silent failures |
| **Proposed Remediation** | 1. Add `flashMessage` to `ui/static/js/utils.js` (or create `ui/static/js/ui.js` export)<br>2. Implementation: toast/notification system (consistent with rest of UI)<br>3. Replace all 9 `U.flashMessage()` calls with new API<br>4. Add error boundary for IBM dashboard |
| **Regression Test** | - Load IBM dashboard → submit job → verify toast appears<br>- Verify no console errors<br>- Test success/error/info message types |
| **Status** | **PLANNED** — Frontend fix; requires UI component |
| **Dependencies** | G-08 (untracked dashboard promotion) |

---

### G-06: IBM UI Measure Gate Rejected (P1)

| Field | Detail |
|---|---|
| **Component** | Frontend (`ibm_quantum_dashboard.js`) ↔ Backend (`ibm_quantum.py` measure endpoint) |
| **Evidence** | - Dashboard sends measure request with contract mismatch<br>- Backend returns 400 (validation error)<br>- Parameter names/types differ between UI and API |
| **Impact** | Measure functionality broken; cannot execute quantum circuits from dashboard |
| **Proposed Remediation** | 1. Define shared TypeScript/Python contract (Pydantic model + TS interface)<br>2. Align dashboard payload with `MeasureRequestSchema`<br>3. Add contract test: UI payload validates against backend schema<br>4. Document contract in `IBM_QUANTUM_PROVIDER_CONTRACT.md` |
| **Regression Test** | - Dashboard measure → verify 200 OK<br>- Verify circuit results displayed<br>- Contract validation in CI |
| **Status** | **PLANNED** — Requires UI + API alignment |
| **Dependencies** | G-05 (flashMessage), G-08 (promotion) |

---

### G-07: Package-Consolidation Refactor Incomplete (P1)

| Field | Detail |
|---|---|
| **Component** | Source Code (`src/q_guardian/backends/`, `detectors/`, `fusion/`, `pipelines/`), Legacy `adapters/` |
| **Evidence** | - 87 changes: 19M, 5D, 63U<br>- 5 `_init__.py` deleted (tracked), 4 `__init__.py` added (untracked)<br>- Legacy `adapters/` (9 files, 5 stubs) still present<br>- Import compatibility unverified |
| **Impact** | Non-reproducible HEAD; broken imports possible; tests may not cover new packages; release blocked |
| **Proposed Remediation** | 1. **Per D-002**: Preserve in isolation; inspect before completion<br>2. Complete import audit: grep all `q_guardian.adapters` → migrate to new packages<br>3. Remove 5 adapter stubs (autogen, crewai, google_adk, openai_agents, semantic_kernel)<br>4. Promote 4 `__init__.py` to tracked<br>5. Run full test suite; fix broken imports<br>6. Remove legacy `adapters/` after migration verified |
| **Regression Test** | - `python -c "import q_guardian.backends, q_guardian.detectors, q_guardian.fusion, q_guardian.pipelines"`<br>- Full test suite passes<br>- No `q_guardian.adapters` imports remain |
| **Status** | **PRESERVED (D-002)** — Do not auto-complete; inspect first |
| **Owner Decision** | D-002: Inspect and validate before approving further changes |

---

### G-08: IBM Endpoints/Dashboard/Test Untracked (P1)

| Field | Detail |
|---|---|
| **Component** | Git / IBM Integration (8 untracked files in main_candidate) |
| **Evidence** | - `src/q_guardian/api/v1/endpoints/ibm_quantum.py` (32 KB)<br>- `src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`<br>- `tests/unit/test_ibm_quantum_integration.py`<br>- 5 hardware docs in `docs/quantum/hardware/`<br>- All UNTRACKED; not in release commit |
| **Impact** | Active development not in release; loss risk if working tree reset; CI doesn't test IBM code |
| **Proposed Remediation** | 1. **Per D-001**: Promote after snapshot verification, secret scan, ownership verification<br>2. Secret scan: COMPLETE (no secrets found)<br>3. Ownership: Verify authored by current team<br>4. Single commit: `feat(ibm): promote IBM Quantum integration to tracked`<br>5. Add to CI test matrix |
| **Regression Test** | - `git status` → no untracked IBM files<br>- CI runs IBM integration test<br>- `git log --oneline` shows promotion commit |
| **Status** | **PROMOTION PLANNED (D-001)** |
| **Owner Decision** | D-001: Promote with safeguards; separate commit |

---

### G-09: qv2 Bundle + Preprocessing Unintegrated (P1)

| Field | Detail |
|---|---|
| **Component** | Model Registry (`artifacts/quantum_model_v2_phase3/`), Quantum Preprocessing (`src/q_guardian/quantum/preprocessing.py`) |
| **Evidence** | - `quantum_model_v2_phase3` bundle ONLY in main_candidate + phase3_qv2<br>- `preprocessing.py` (19 KB) UNIQUE to main_candidate<br>- Not integrated into main model registry/loading<br>- Phase 3 QV2 worktree has research/ dir with variant |
| **Impact** | Model variant not available in consolidated platform; preprocessing capability isolated |
| **Proposed Remediation** | 1. Add `quantum_model_v2_phase3` to model registry with `phase: "qv2"` tag<br>2. Integrate `preprocessing.py` into quantum pipeline (if validated)<br>3. Document qv2 variant in model provenance docs<br>4. Ensure `quantum_model_v2_phase3` loads via `ModelManager` |
| **Regression Test** | - `ModelManager.load("quantum_model_v2_phase3")` → success<br>- Preprocessing runs without error<br>- Model provenance includes qv2 tag |
| **Status** | **PLANNED** — Requires model registry update |
| **Dependencies** | G-07 (package refactor), G-11 (unsafe loader) |

---

### G-10: Phase2 SDK/Response Engine Absent (P1)

| Field | Detail |
|---|---|
| **Component** | SDK (`src/q_guardian/sdk/`), Response Engine (`src/q_guardian/response/`) |
| **Evidence** | - Phase 2 worktree audit shows missing sdk/response engine<br>- Main_candidate HAS both (sdk: client.py, guardian.py; response: full engine)<br>- Other phase snapshots may have partial implementations |
| **Impact** | Inconsistent capabilities across phase snapshots; consolidation may miss features |
| **Proposed Remediation** | 1. Inventory SDK/Response in all 11 repos<br>2. Main_candidate has most complete (client.py UNIQUE, guardian.py updated)<br>3. Consolidate to main_candidate version<br>4. Document any unique features in older snapshots |
| **Regression Test** | - SDK client imports and instantiates<br>- Response engine processes scan result<br>- All submodules load |
| **Status** | **INVESTIGATE** — Main_candidate appears to be superset |
| **Dependencies** | G-07 (package refactor may affect imports) |

---

### G-11: Legacy Unsafe Loader Reachable (P0) — **CRITICAL**

| Field | Detail |
|---|---|
| **Component** | Models (`src/q_guardian/models/loading.py`), Model Bundles (`artifacts/*/model/hybrid_evaluator.joblib`) |
| **Evidence** | - `loading.py` exports `load_model_bundle()` using `joblib.load()` / `pickle.load()`<br>- No integrity verification before deserialization<br>- Arbitrary code execution via malicious `.joblib`/`.pkl`<br>- Classical validation found bundle SHA256 matches NO training run |
| **Impact** | **RCE via model bundle** — supply chain attack vector; malicious bundle executes code on load; production compromise |
| **Proposed Remediation** | 1. **Immediate**: Add integrity verification to `load_model_bundle()`:<br>   - Verify SHA256 against manifest before deserialization<br>   - Reject bundle if hash mismatch<br>2. Add HMAC signature verification (optional, for signed bundles)<br>3. Deprecate `loading.py` unsafe path; migrate to `artifact_integrity.py` verified loader<br>4. Add safety test: malicious bundle rejected<br>5. Document: only verified bundles from `artifacts/` loadable |
| **Regression Test** | - Valid bundle (correct SHA256) → loads successfully<br>- Corrupted bundle (1 byte flipped) → rejected with integrity error<br>- Malicious pickle payload → rejected (not executed) |
| **Status** | **CRITICAL — REMEDIATION REQUIRED BEFORE PHASE 5B** |
| **Dependencies** | Uses `artifact_integrity.py` (already exists, 6 KB) |

---

## 3. Remediation Priority Order

| Priority | Gap IDs | Rationale |
|---|---|---|
| **1 (Immediate)** | G-04, G-11 | Cross-user data leakage + RCE via model loader — production blockers |
| **2 (Phase 5A Gate)** | G-03, G-01 | Dependency fix + honest hardware docs — enable clean install & compliance |
| **3 (Phase 5B)** | G-02, G-05, G-06, G-08, G-09 | IBM integration completeness — requires G-04 auth first |
| **4 (Phase 5B/C)** | G-07, G-10 | Package refactor + SDK/Response consolidation — after imports stable |

---

## 4. Regression Test Suite (Proposed)

| Test ID | Gap | Test Description | Automation |
|---|---|---|---|
| SEC-001 | G-04 | User A creates scan → User B lists → User B sees 0 results | CI integration test |
| SEC-002 | G-04 | MongoDB connection without credentials → fails | CI unit test |
| SEC-003 | G-11 | Valid bundle (correct SHA256) → loads | CI unit test |
| SEC-004 | G-11 | Corrupted bundle (1 byte flipped) → rejected | CI unit test |
| SEC-005 | G-11 | Malicious pickle payload → rejected (not executed) | CI security test |
| SEC-006 | G-03 | `pip install -e .` → no import errors | CI install test |
| SEC-007 | G-03 | `pip install -e .[ibm-hardware]` → IBM backend loads | CI optional test |
| SEC-008 | G-01 | No docs claim hardware execution | CI doc lint |
| SEC-009 | G-01 | IBM endpoint returns `hardware_validated: false` | CI API test |
| SEC-010 | G-02 | IBM job persists across API restart | CI integration test |

---

## 5. Compliance Confirmation

✅ No code modified — remediation plans only  
✅ All G-01 through G-11 addressed with severity, evidence, impact, remediation, regression test, status  
✅ Critical items (G-04, G-11) flagged as pre-Phase-5B requirements  
✅ Owner decisions D-001..D-008 referenced where applicable  
✅ Dependencies between gaps documented