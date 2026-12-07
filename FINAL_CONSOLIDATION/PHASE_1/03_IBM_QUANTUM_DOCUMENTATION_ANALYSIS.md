# 03 — IBM Quantum Documentation Analysis

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Source of truth folder:** `docs/quantum/hardware/` (7 files) + `docs/QUANTUM_BACKEND_ARCHITECTURE.md`
**Prepared:** 2026-12-07

---

## 1. Documents analyzed

| # | File | Role | Key statement |
|---|---|---|---|
| 1 | `IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` | Completion/verification report | **PASS WITH LIMITATIONS**; API blocker fixed; **no physical QPU execution** |
| 2 | `IBM_QUANTUM_SETUP.md` | Setup/integration guide | Configure credentials; **no hardware execution performed** |
| 3 | `HARDWARE_EXECUTION_GUIDE.md` | How-to for real hardware | Procedure only; **no job submitted** |
| 4 | `HARDWARE_VS_SIMULATOR.md` | Conceptual comparison | Simulator vs QPU differences; **no execution** |
| 5 | `BELL_STATE_EXPERIMENT.md` | Proposed Bell-state experiment | **DESIGN ONLY**; not run |
| 6 | `BELL_STATE_EVIDENCE_PLANNED.json` | Planned evidence scaffold | Empty/unfilled plan |
| 7 | `BELL_STATE_EVIDENCE_TEMPLATE.json` | Evidence template | Blank template |
| — | `docs/QUANTUM_BACKEND_ARCHITECTURE.md` | Backend design (915 lines) | No-substitution guarantee; runtime backend + provenance |

**Referenced-but-absent:** `IBM_QUANTUM_CONTINGENCY_PLAN.md` and `IBM_QUANTUM_INTEGRATION_TASKS.md` are cited in other docs but **do not exist** on disk. This is a documentation-integrity gap (report 05).

---

## 2. What was implemented (code-level, documented)

From the completion report and backend architecture:

- **IBM Quantum REST/API integration** exposed through the FastAPI layer (8 routes) — e.g. `src/q_guardian/api/v1/endpoints/ibm_quantum.py` with:
  - `require_permission("quantum:hardware:manage")` (line 187)
  - `quantum:hardware:read` (256/332), `:execute` (426), `:monitor` (515), `:results` (584), `:history` (658).
- **Permission catalog fix** — `quantum:hardware:manage` added to the admin-only declarable set (alongside `apikey:manage`) in `src/q_guardian/security/http_auth.py`; the other five permissions assigned to operator/analyst/service under least privilege. This cleared the original blocker:
  `ValueError: Unknown permission: 'quantum:hardware:manage'` (raised at import time by `require_permission` because FastAPI evaluates route dependencies during module import).
- **Backend manager singleton** — `q_guardian/quantum/backends/manager.py::get_backend_manager`; resolves the in-progress refactor so `ibm_quantum.py` and the manager agree.
- **`QiskitRuntimeBackend`** — `_try_init` acquires an IBM token from the `SecretManager` under the grant `quantum.runtime`; not from plaintext env.
- **UI surface** — `ui/static/js/views/ibm_quantum_dashboard.js` and settings wiring.

### 2.1 Backend design and the no-substitution guarantee

`docs/QUANTUM_BACKEND_ARCHITECTURE.md` documents a `BackendManager` that selects among backends and **never silently substitutes a simulator for real hardware**. If a hardware backend is requested and unavailable, it fails explicitly (`BackendNotAvailableError`) rather than degrading to simulation. This is a deliberate integrity property: results provenance distinguishes simulator vs QPU. The same doc snapshots branch `feature/auth-middleware-wiring` at HEAD `970a177`.

### 2.2 Provenance

The quantum subsystem records backend/provider provenance so a result can be attributed to a simulator backend vs a hardware backend. Combined with the no-substitution rule, this means any hardware-labeled result would have required an actual QPU job — **and no such job exists** in the evidence set.

---

## 3. Hardware execution status — the decisive table

| Milestone | Status | Evidence |
|---|---|---|
| Backend classes implemented (simulator, `QiskitRuntimeBackend`, PennyLane) | **YES** | `QUANTUM_BACKEND_ARCHITECTURE.md`, QV-5 |
| IBM API integration + routes + permissions | **YES** | `IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` |
| Secret-managed token path (`quantum.runtime`) | **YES (code)** | backend architecture |
| Live IBM account authentication during tests | **NO** | completion report; no credentials |
| Physical QPU job submitted | **NO** | **"Physical QPU execution: Not performed"** |
| QPU results / counts collected | **NO** | no evidence artifact |
| Bell state executed on hardware | **NO** | `BELL_STATE_EXPERIMENT.md` = **DESIGN ONLY** |
| Qiskit / Aer / qiskit-ibm-runtime installed | **NO** | `IBM_QUANTUM_SETUP.md` |

---

## 4. What the completion report actually certifies

`IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` (2026-12-07, branch `release/v2.0.0-publication`, HEAD `e1c4c8c5a788d9f6e9302e26751104a816852753`):

- Verdict: **PASS WITH LIMITATIONS**.
- Resolved the API import blocker (the unregistered permission); the 9 previously blocked unit files now collect and run.
- **Full unit regression: 3,434 collected → 3,385 passed, 49 skipped, 0 failed.**
- **Limitation (verbatim intent):** no physical QPU job was executed because no live IBM credentials were supplied.
- Reproduce: `python -m pytest tests/unit --collect-only -q` or `python -c "import q_guardian.api"`.

**Interpretation:** this certifies that the *integration code and permission model are correct and the unit suite is green*. It does **not** certify any hardware execution, any QPU result, or that the integration was exercised against a real IBM backend.

---

## 5. Bell-state experiment

`BELL_STATE_EXPERIMENT.md` describes a Bell-state (e.g. preparing `|Φ⁺⟩`, measuring correlation) intended as the first hardware smoke test. It is explicitly **design only**:

- `BELL_STATE_EVIDENCE_PLANNED.json` is a plan/scaffold.
- `BELL_STATE_EVIDENCE_TEMPLATE.json` is a blank evidence template.
- No `job_id`, no backend name, no counts, no calibration timestamp, no result hash anywhere in the evidence files.

Therefore **there is no evidence of a Bell state having been run on real hardware**.

---

## 6. Consistency across documents

- All 7 hardware docs **agree**: integration is implemented; hardware is **not** executed; the Bell state is a plan.
- The master document (`Q_GUARDIAN_MASTER_DOCUMENTATION.md`) independently states the quantum work is **simulator-only** and that IBM hardware was never verified. This is consistent.
- The only nuance to manage in downstream messaging: "IBM Quantum **integration** complete / PASS" can be misread as "IBM Quantum **hardware** validated." The documents themselves are careful; any summary must keep the distinction explicit.
- The QV-5 verdict ("PASS, research-grade") is scoped to **simulator** functionality and is consistent with "no hardware" — it lists "Real hardware execution — No credentials/access" under "What Was NOT Done."

---

## 7. Risks and gaps

1. **No physical execution ⇒ no empirical QPU claim.** Any statement that Q-Guardian "runs on IBM quantum hardware" would be false per the evidence.
2. **Missing planning docs** (`CONTINGENCY_PLAN`, `INTEGRATION_TASKS`) referenced elsewhere — traceability gap.
3. **No runtime dependency present** (qiskit-ibm-runtime) — the hardware path is code-complete but unexercised in the documented environment.
4. **Refactor residue** — Phase 5.1 noted `get_backend_manager` export and `_backend` vs `_backends` attribute mismatches during the concurrent edit; the completion report says these were resolved, but they indicate the hardware backend is fragile under concurrent change.
5. **Credential-dependent** — the entire hardware path is untested end-to-end because no live credentials existed.

---

## 8. Verdict (IBM Quantum)

- **Implementation:** complete, unit-tested, PASS WITH LIMITATIONS.
- **Hardware:** not executed. Bell state = design only. No QPU evidence.
- **Allowed claim:** "IBM Quantum provider integration is implemented and unit-verified; no physical hardware execution has been performed."
- **Disallowed claims:** any implication of QPU runs, hardware results, hardware-validated Bell state, or production hardware readiness.

---

## 9. Evidence checklist for future hardware validation (not yet satisfied)

- [ ] Live IBM credentials provisioned via `SecretManager` (`quantum.runtime`), not env plaintext.
- [ ] Backend selection returns a real QPU (`BackendNotAvailableError` not triggered).
- [ ] Bell-state job submitted; `job_id` recorded.
- [ ] Counts + backend calibration snapshot captured to `BELL_STATE_EVIDENCE_*`.
- [ ] Provenance shows provider = IBM hardware (not simulator).
- [ ] Result hash + timestamp + reproducibility note stored.
