# 02 — Development History and Phase Analysis

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Prepared:** 2026-12-07

**Sourcing rule:** every claim below is tied to a document or commit recorded in the repositories. Where a relationship is inferred from branch topology rather than stated, it is marked **[inferred]**. Dates are from documents, not from filesystem mtimes.

---

## 1. Timeline (documented)

| Date | Milestone | Evidence |
|---|---|---|
| 2026-08-06 | Latest **release tag** in CHANGELOG: `[1.1.0]` (2,650 tests) | `CHANGELOG.md` |
| (pre-1.0) | v0.6.0: `BayesianFusionStrategy` shipped **interface-only (deferred)** | `CHANGELOG.md` |
| earlier | v1.0.0 — 2,339 tests | `CHANGELOG.md` |
| 2026-11-30 | Security audit corrected QSVM artifacts; paper drafted | `docs/security/SECURITY_AUDIT_2026-11-30.md`, `research/papers/Q-Guardian_Paper.md` |
| 2026-12-02 | **QV-5 complete** — quantum subsystem PASS (513/513), commit `2c8b14f` | `reports/quantum_verification/QV5_FINAL_VERDICT.md` |
| 2026-12-03 | **Phase 7 final verification → FAIL** (3 blocking defects) | `docs/PHASE7_FINAL_VERIFICATION_REPORT.md` |
| 2026-12-03→04 | Final-product completion / research remediation | `Q_Gaudrail_backups/final_completion_2026-12-03/`, `research/…/final_validation_evidence/remediation/` |
| 2026-12-04 | ML contribution audit + quantum E1–E5 verdicts (NO advantage) | `research/…/ml_contribution_audit/ML_CONTRIBUTION_AUDIT.md`, `research/…/e1_e5_quantum_experiments/VERDICTS.md` |
| 2026-12-05 | Master documentation updated (v2.0.0 Research/Supervised Pilot) | `docs/Q_GUARDIAN_MASTER_DOCUMENTATION.md` |
| 2026-12-06 | **Deferred/held work** written (Phase 2 unmerged, models held) | `docs/release/DEFERRED_AND_HELD_WORK.md` |
| 2026-12-07 | **IBM Quantum integration completion** — PASS WITH LIMITATIONS, no QPU | `docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` |
| (latest) | **Phase 5.1 release closure** — v2.0.0 packaging, HEAD `e1c4c8c` | `docs/release/phase_reports/PHASE5_1_RELEASE_CLOSURE_REPORT.md` |

---

## 2. Version history

| Version | Tests (documented) | Notes |
|---|---:|---|
| v0.6.0 | — | `BayesianFusionStrategy` interface-only, deferred |
| v1.0.0 | 2,339 | first consolidated release |
| v1.1.0 (2026-08-06) | 2,650 | latest **CHANGELOG** tag |
| v1.2.0 | — | described as "in progress" in CHANGELOG |
| v2.0.0 (current) | see §4 | README badge says "2755 passing" (**stale**, see report 05) |

The README advertises **v2.0.0** while CHANGELOG stops at **v1.1.0**; the v2.0.0 story lives in `docs/release/` and the master document, not in CHANGELOG. This is a documentation gap (report 05).

---

## 3. Phase-by-phase analysis

### 3.1 Core build phases 1–4 (foundation + security)
- **Phase 1–2:** core framework (detection pipeline, policy/risk, response, SDK, secrets). Phase 2 produced a substantial **enterprise architecture** extension that was **never committed into the release** (see 3.3).
- **Phase 3 (`1f62c37`):** security/API hardening, default-deny authorization, audit contract, worktree isolation. Verified by `research/validation/phase3_security/` (12 reports) and `docs/historical/phase3/`.
- **Phase 4 (`57918cb`):** API security, model security, performance/scalability, deployment readiness. Verified by `docs/release/phase_reports/PHASE4_*.md` (10 reports).
- The core build is the layer that survives into v2.0.0; Phase 3/4 artifacts report passing gates on their own worktrees.

### 3.2 Quantum verification track (QV-1 … QV-5)
- Independent quantum audits: `reports/quantum_verification/PHASE_QV1…QV5`.
- **QV-5 (2026-12-02, commit `2c8b14f`) → PASS**: 513/513 quantum tests, PSD/unitarity/symmetry verified, "no quantum advantage claimed — classical baselines outperform". Explicit "not done" list: no QAOA/VQE, **no real hardware execution**, no error mitigation.
- This PASS is **scoped to the quantum subsystem on simulators**; it is not a verdict on the integrated product (contrast Phase 7 FAIL).

### 3.3 Phase 2 enterprise work — deferred, unmerged
- Lives in `D:\Projects\Quantum\Q_Gaudrail_phase2`, branch `phase2/architecture` @ `2c8b14f` (an ancestor of the release).
- **174 uncommitted files** (120 modified + 54 untracked); preserved read-only via a SHA-256 manifest at `research/experiments/quantum_integration_phase3/final_validation_evidence/remediation/phase2_worktree_manifest.json`.
- Its own report says "Phase 2 is NOT claimed complete until re-verified". Deferred because it touches auth/authz/secrets/SDK and merging unverified changes would invalidate release validation.
- **Not part of v2.0.0.** See `docs/release/DEFERRED_AND_HELD_WORK.md`.

### 3.4 Phase 5 — frontend/operations (`0331f8e`)
- Delivered UI/operations features and produced Phase-5 reports (`PHASE5_*` in `docs/release/phase_reports/`).
- **Conflict:** Phase 5 modified six security-critical files in a way that **conflicts with Phase 3–4 (`1f62c37`) and Phase 6 (`208b224`)** — the six phases do not form one buildable app (source of Phase 7 blocker B1).

### 3.5 Phase 6 — deployment hardening (`208b224`)
- Added deployment/ops hardening, but **accepts placeholder secrets** (Phase 7 defect **P7-D2, High**) — a config can boot with weak/placeholder credentials.

### 3.6 Phase 7 — independent verification (2026-12-03) → **FAIL**
`docs/PHASE7_FINAL_VERIFICATION_REPORT.md` verdict **FAIL**, three blocking items:
1. **B1 — Not one buildable app:** Phase 5 (`0331f8e`) conflicts with Phase 3–4 (`1f62c37`) and Phase 6 (`208b224`) across **six security-critical files**.
2. **B2 — P7-D2 (High):** Phase 6 accepts **placeholder secrets**.
3. **B3 — Honesty/consistency defects** in the integrated delivery claims.
- Full test scope used by Phase 7: **4,864** (a different scope than the unit-only runs below).

### 3.7 Phase 5.1 — release closure / packaging (v2.0.0)
`PHASE5_1_RELEASE_CLOSURE_REPORT.md` — verdict **PASS WITH LIMITATIONS — BLOCKED API REGRESSION**:
- Source branch `release/v2.0.0-publication`, HEAD `e1c4c8c5…`.
- Package import, dependency isolation (core/api/db/ml/quantum extras), wheel+sdist build, fresh-venv install matrix, external quickstart, license SPDX, all PASS.
- **API regression blocked by a concurrent IBM Quantum edit** that declared an unregistered permission `quantum:hardware:manage`; a stable snapshot ran **3,420 collected → 3,354 passed, 49 skipped, 17 failed**, all 17 attributed to the concurrent quantum work.
- Explicitly **"not a claim that the complete regression suite passed."**
- Follow-up (§14): IBM work later resolved the blocker → full unit suite green (see 3.8).

### 3.8 IBM Quantum integration (2026-12-07)
`IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` — **PASS WITH LIMITATIONS**:
- Permission blocker fixed (least-privilege: `quantum:hardware:manage` admin-only), 8 routes / 6 permissions, backend-manager singleton.
- Full unit suite: **3,434 collected → 3,385 passed, 49 skipped, 0 failed**.
- **No physical QPU job executed** (no live IBM credentials). Bell state remains **DESIGN ONLY**. Detailed in report 03.

---

## 4. Test-count evolution and scope caveat

| Source | Tests | Scope | Verdict/context |
|---|---:|---|---|
| CHANGELOG v1.0.0 | 2,339 | suite (old) | release |
| CHANGELOG v1.1.0 | 2,650 | suite (old) | release |
| README badge | 2,755 | "passing" | **stale** vs actual |
| Paper (`Q-Guardian_Paper.md`) | 3,955 | suite | publication |
| Phase 5.1 snapshot | 3,420 collected (3,354 pass/17 fail) | `tests/unit` | concurrent-blocked |
| IBM completion (final) | 3,434 collected (3,385 pass/0 fail) | `tests/unit` | PASS (no QPU) |
| QV-5 | 513 | `tests/quantum` | quantum subsystem PASS |
| Phase 7 | 4,864 | full `tests` | overall FAIL |

**Interpretation:** the large spread is partly **scope** (`tests/unit` ≪ full `tests`; quantum subset separate). The README's "2755" is nonetheless inconsistent with every recent run and should not be trusted. Do not treat any single number as "the" test count without its scope.

---

## 5. Branch / commit topology (documented + [inferred])

- `2c8b14f` — QV-5 baseline; ancestor of the release; ancestor of `phase2/architecture`.
- `4aef8ed`, `82d8262`, `57918cb` (phase 4), `3b9a4c1`, `1f62c37` (phase 3–4), `0331f8e` (phase 5), `208b224` (phase 6) — phase progression on `feature/auth-middleware-wiring` (HEAD seen as `970a177`/`1f62c37` in architecture docs).
- `e1c4c8c5a788d9f6e9302e26751104a816852753` — `release/v2.0.0-publication` HEAD (canonical).
- Research snapshots: `2f5ae89` (quantum-advantage baseline), `e56cb6d`/`e56cb6dc…` (Phase-7 integration worktree), `58a5a8b`, `980bea8` (fresh-clone checks), `914dec0` (research hub pinned).
- **[inferred]** Phase 5/6 were merged/serialized onto the same branch, producing the cross-phase security-file conflicts that Phase 7 flagged.

---

## 6. What actually shipped vs what is deferred

**In v2.0.0 (documented):**
- Library + server packaging with extras; rules-first detection pipeline; classical ML; quantum **simulator** backends; IBM Quantum **API integration** (no QPU); policy/RBAC/audit; response/recovery modules; UI; deployment configs.

**Deferred / held (not shipped, per `DEFERRED_AND_HELD_WORK.md`, 2026-12-06):**
- Phase 2 enterprise security/architecture (174 uncommitted files) — unverified.
- `artifacts/quantum_model_v2/` (2,473,436 B, `f8d2de31…`, 32 shots) — no evaluation/provenance; distinct from verified `quantum_model_v2_phase3`.
- `artifacts/quantum_model_v1/` — no publish decision.
- Raw/third-party datasets (licence unverified; `EXTERNAL_DATA.md`).
- Four root reports, diagrams, scratch scripts — awaiting decision.

---

## 7. Consolidated phase verdicts

| Phase | Verdict | Scope | Key caveat |
|---|---|---|---|
| QV-1…QV-5 | **PASS** | quantum subsystem (simulator) | no hardware; no advantage |
| Phase 3 | PASS (own tree) | security/API | later conflicted by Phase 5 |
| Phase 4 | PASS (own tree) | security/scalability | later conflicted by Phase 5 |
| Phase 2 (enterprise) | **DEFERRED** | auth/authz/SDK | uncommitted, unverified |
| Phase 5 | Delivered | frontend/ops | conflicts with 3–4/6 (6 files) |
| Phase 6 | Delivered | deployment | placeholder secrets (P7-D2) |
| **Phase 7** | **FAIL** | integrated product | 3 blockers (B1/B2/B3) |
| Phase 5.1 | **PASS WITH LIMITATIONS** | packaging | API regression concurrent-blocked |
| IBM Quantum | **PASS WITH LIMITATIONS** | provider integration | **no QPU execution** |
| Research (advantage) | **NEGATIVE** | quantum advantage | not demonstrated |

---

## 8. Honest summary

The project has a broad, well-instrumented engineering history with multiple independent verification tracks, and its documentation is unusually candid about limitations. The central tension in the history is that **per-phase and per-subsystem PASS verdicts (QV-5, Phase 3/4, packaging)** coexist with an **integrated-product FAIL (Phase 7)** caused by cross-phase security-file conflicts and placeholder-secret handling, and with a **deferred enterprise-security workstream** that was never merged. The release that exists (v2.0.0) is a packaging-validated library/server with an integrated IBM API (no hardware), not a product that passed end-to-end independent verification as one buildable app.
