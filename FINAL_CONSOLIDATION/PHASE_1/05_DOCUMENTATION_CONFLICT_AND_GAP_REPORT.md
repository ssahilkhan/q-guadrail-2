# 05 — Documentation Conflict and Gap Report

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Prepared:** 2026-12-07

Severity: **S1** = misleading if taken at face value; **S2** = inconsistent but resolvable; **S3** = cosmetic/duplication. "Resolution" states which source wins and how downstream text must phrase it.

---

## 1. Conflicts

### C1 — Version drift: README v2.0.0 vs CHANGELOG v1.1.0 (S2)
- `README.md` advertises **v2.0.0** and a **"2755 passing"** test badge.
- `CHANGELOG.md` stops at **`[1.1.0] — 2026-08-06`** (v1.0.0 = 2,339, v1.1.0 = 2,650); v1.2.0 "in progress".
- Actual recent runs: Phase 5.1 snapshot **3,354 passed**/`tests/unit`; IBM final **3,385 passed**/`tests/unit`; Phase 7 **4,864**/full `tests`.
- **Resolution:** v2.0.0 exists in `docs/release/` and the master doc but was never added to CHANGELOG; the "2755" badge is stale. Treat CHANGELOG as incomplete, not authoritative for v2.0.0; treat any single test count as **scope-bound**.

### C2 — Test-count inconsistency across documents (S2)
- 2,339 / 2,650 / 2,755 / 3,955 (paper) / 3,420 (Phase 5.1 collected) / 3,434 (IBM final) / 4,864 (Phase 7) / 513 (QV-5 quantum).
- Partly **scope** (`tests/unit` vs full `tests` vs `tests/quantum`), partly **staleness** (2,755), partly **snapshot timing** (concurrent edits).
- **Resolution:** always print the scope with the number. The defensible current figures are **3,385 unit tests (IBM final, 0 fail)** and **4,864 full-suite (Phase 7, FAIL due to integration defects, not test failures per se)**.

### C3 — `BayesianFusionStrategy`: "interface-only" vs "complete" (S1)
- `CHANGELOG.md` v0.6.0: `BayesianFusionStrategy` shipped **interface-only (deferred)**.
- README/master docs describe a **complete hybrid fusion with six strategies**.
- **Resolution:** the six-strategy fusion exists in docs/architecture and master, but the CHANGELOG's "interface-only" note was never retracted. Likely later completed without a changelog entry. Downstream text should say "fusion is documented as implemented; the historical changelog entry is stale."

### C4 — IBM "integration complete / PASS" vs "no hardware" (S1 if misread)
- `IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md`: **PASS WITH LIMITATIONS**, unit-green.
- Same report + master + QV-5: **no physical QPU execution**, Bell state **DESIGN ONLY**.
- **Resolution:** "integration" ≠ "hardware validated." Mandatory phrasing: "IBM Quantum **provider integration** is implemented and unit-verified; **no physical hardware has been executed**."

### C5 — QV-5 "PASS" vs Phase 7 "FAIL" vs Master "no advantage" (S2)
- QV-5 = PASS (**quantum subsystem, simulator**, 513 tests).
- Phase 7 = FAIL (**integrated product**, cross-phase conflicts).
- Master = **no quantum advantage**, simulator-only.
- These are **different scopes**, not contradictions. **Resolution:** never quote QV-5 PASS as product readiness, nor Phase 7 FAIL as quantum-subsystem failure.

### C6 — "Production-ready / release" vs "Research / Supervised Pilot, not production" (S1)
- README frames a **v2.0.0 release**; Phase 5.1 certifies **packaging**.
- Master doc and QV-5 frame it as **Research / Supervised Pilot**, "not production-ready"; QV-5 "next milestones" still lists production hardening as future work.
- Phase 7 FAIL further undercuts a production-ready claim.
- **Resolution:** position as "research-grade release / supervised pilot; production hardening and independent end-to-end verification outstanding."

### C7 — ML improves detection vs ML contributes ~nothing (S1)
- Some narrative implies ML materially improves detection.
- `ML_CONTRIBUTION_AUDIT.md`: ML changes **2/100** decisions, **0 newly flagged**; **22/510**; decision from findings alone; **ML cannot independently flag/block**; **fails open**.
- **Resolution:** ML is an auxiliary score, not a decision driver. Do not claim ML-driven detection gains.

### C8 — External FPR figures (S2)
- Default-threshold external **FPR 0.42**; validation-threshold transfer **FPR 0.70**; guarded operating point **FPR 0.125 / F1 0.671**; guardrail relaxed **0.15 → 0.30**.
- These are **different operating points**, not one number.
- **Resolution:** always pair an FPR with its threshold and dataset. Never cite "FPR 0.125" without the tuned-threshold caveat.

### C9 — Length-sensitivity direction erratum (S1)
- Earlier docs: "benign prompts long / malicious short."
- `ML_CONTRIBUTION_AUDIT.md`: actual is **benign short / malicious long**.
- **Resolution:** corrected direction wins; older statements are wrong.

### C10 — Duplicate phase-report trees (S3)
- Same-named reports (e.g. `PHASE7_FINAL_VERIFICATION_REPORT.md`, `QUANTUM_BACKEND_ARCHITECTURE.md`, `Q_GUARDIAN_MASTER_DOCUMENTATION.md`) exist in `docs/`, `docs/historical/`, and `docs/architecture/`.
- **Resolution:** canonical = live `docs/` and `docs/release/phase_reports/`; `historical/` = evolution only. `DEGRADED_DETECTION_POLICY.md` duplicated in `docs/` and `docs/architecture/`.

### C11 — License status (S3)
- `LICENSE_PENDING.md` coexists with an MIT `LICENSE`; Phase 5.1 confirms `License-Expression: MIT`. **Resolution:** MIT is in effect; the "PENDING" filename is legacy.

### C12 — Referenced-but-missing IBM docs (S2)
- `IBM_QUANTUM_CONTINGENCY_PLAN.md`, `IBM_QUANTUM_INTEGRATION_TASKS.md` are referenced but **absent**. **Resolution:** treat references as dangling; do not rely on them.

### C13 — Phase 7 test number `4864` vs `4888` (S3)
- Phase 7 report and surrounding notes cite both 4,864 and 4,888. Likely collected-vs-executed or snapshot drift.
- **Resolution:** cite "≈4,864–4,888 full-suite" with a snapshot caveat.

### C14 — Duplicated/divergent worktrees across the workspace (S2)
- ~15 near-identical phase worktrees each with ~93 docs; SHA-256 shows **1,002 unique docs** in **3,164** (≈68% duplication). Choosing the wrong tree risks citing stale claims.
- **Resolution:** `Q_Gaudrail_main_candidate` is canonical; other trees are evidence, not truth.

---

## 2. Gaps (absent or unverified)

| # | Gap | Status | Consequence |
|---|---|---|---|
| G1 | Physical QPU execution (IBM) | **Absent** | No hardware claim permitted |
| G2 | Independent end-to-end verification of one buildable app | **Failed (Phase 7)** | Product not independently signed off |
| G3 | External (non-author) peer review of research | **Not completed** | Paper is internally reviewed only |
| G4 | Phase 2 enterprise security/authz | **Deferred, unmerged** (174 files) | Stated enterprise authz not in release |
| G5 | `artifacts/quantum_model_v2/` (2.47 MB, 32 shots) | **Held, unevaluated** | Unverified model present in tree |
| G6 | Deployed model provenance | **Unproven** (hash unmatched to 12 runs) | Cannot attest what trained the model |
| G7 | Threshold calibration transfer | **Fails OOD** (FPR 0.42→0.70) | Out-of-domain reliability weak |
| G8 | ML decision contribution | **Negligible** | ML not a security driver |
| G9 | Multi-tenancy / real OPA/Cedar | **Not implemented** (master "not done") | Enterprise authz not real |
| G10 | OpenTelemetry tracing / drift detection / horizontal scaling | **Not implemented** | Ops maturity incomplete |
| G11 | Response/recovery wired to scan path | **Not integrated** | Response is modular, not end-to-end |
| G12 | SDK auth/authz complete | **Partial**; authz report-only by default | SDK not enforcing |
| G13 | WildJailbreak / multi-corpus out-of-domain | **Not run** (only JBB 200) | Generalization under-tested |
| G14 | Load/scale evidence in the doc corpus | Load-test JSON exists in `scripts/loadtest/results/` but no narrative report | Performance claims unconsolidated |
| G15 | Canonical v2.0.0 changelog entry | **Missing** | Release history incomplete |
| G16 | PDF/DOCX/PPTX text extraction | **Not done this pass** | Binary-only documents not fully mined |
| G17 | Phase-2 report itself admits 40-file test selection unreconstructable | **Open** | Reproducibility gap in Phase 2 |

---

## 3. Priority to fix before any publication

1. **C4 / C5 / C6** (S1 scope) — the IBM/quantum/production framing; highest risk of misleading a reader.
2. **C3 / C7 / C9** (S1) — stale fusion changelog, ML overclaim, and the length-confound direction.
3. **G1 / G2 / G6** — hardware absent, integrated verification failed, model provenance unproven — these bound every capability claim.
4. **C1 / C2 / C15** — version and test-count hygiene (add a v2.0.0 CHANGELOG entry; qualify every count with scope).
5. **C12 / C14 / G16** — dangling references, worktree duplication, and unextracted binaries (traceability).

---

## 4. One-line integrity statement

The documentation is unusually candid about limitations, but it is **not internally consistent on versioning, test counts, and capability framing**, and it contains **stale changelog entries and a corrected-finding erratum**. Any downstream summary must anchor on the master document + Phase 7 FAIL + IBM "no hardware" + "no quantum advantage" and treat promotional-sounding numbers as scope- and date-bound.
