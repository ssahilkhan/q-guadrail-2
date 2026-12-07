# Phase 5 — Snapshot-Then-Integrate Consolidation Strategy

**Date:** 2026-12-07  
**Status:** READY FOR OWNER REVIEW  
**Prerequisites:** Phase 4.1 coverage validation complete; Implementation-Origin Matrix (IMPLEMENTATION_ORIGIN_MATRIX.csv) and Unresolved-Discovery Register (UNRESOLVED_DISCOVERY_REGISTER.csv) available.

---

## 1. Strategy Overview

**Approach:** Snapshot the strongest verified implementation of each subsystem from across the 10+ workspace repositories, then integrate into a single coherent Q-Guardian platform in `Q_Gaudrail_main_candidate`.

**Principle:** Main_candidate is the consolidation destination (most evolved, active development), but NOT the automatic source of truth. Each subsystem is sourced from the repository with the strongest verified implementation.

**Method:**
1. **Snapshot** — Create immutable git tags/branches for each source repository at their current state
2. **Select** — For each subsystem, choose the strongest implementation per Implementation-Origin Matrix
3. **Integrate** — Apply selected changes to main_candidate via controlled merges/cherry-picks
4. **Verify** — Run test suite, validate architecture, confirm no regressions
5. **Document** — Record provenance of every consolidated component

---

## 2. Subsystem Source Selection (Per Implementation-Origin Matrix)

| Subsystem | Selected Source | Rationale |
|---|---|---|
| **Core Package Structure** | `Q_Gaudrail_main_candidate` | Only repo with consolidated `backends/`, `detectors/`, `fusion/`, `pipelines/` packages (87-change refactor) |
| **Security (auth, pipeline, decision, token_blocklist)** | `Q_Gaudrail_main_candidate` | Largest, most recent files; tracked modifications; 2x size of others |
| **Security (encoding, homoglyph, client_ip, secret_policy, headers, CORS, artifact_integrity)** | Any (all identical) | Stable across all 10 repos; no divergence |
| **ML (base, config, data, events, feature_pipeline, storage)** | Any (all similar) | Stable foundation across all repos |
| **ML Plugin (unified scan)** | `Q_Gaudrail_main_candidate` | 22KB vs 14KB — significant enhancement |
| **Quantum Backends (base, manager, simulator, pennylane, qiskit)** | `Q_Gaudrail_main_candidate` | qiskit_backend.py 35KB vs 22KB; manager.py 11KB vs 9KB; recent modifications |
| **Quantum Models (QSVM, VQC)** | Any (all identical) | Stable across all repos |
| **Quantum Feature Maps / Kernels** | Any (all identical) | Stable across all repos |
| **Quantum Fusion (engine, adapters)** | `Q_Gaudrail_main_candidate` | NEW top-level `fusion/` package with 13KB engine |
| **Quantum Preprocessing** | `Q_Gaudrail_main_candidate` | UNIQUE to main_candidate (19KB) |
| **Quantum Benchmarking / Storage** | `Q_Gaudrail_main_candidate` | Updated in main_candidate |
| **IBM Quantum (API endpoints, dashboard, tests, hardware docs)** | `Q_Gaudrail_main_candidate` | ONLY repo with active development (untracked files); others frozen |
| **SDK (client, guardian)** | `Q_Gaudrail_main_candidate` | client.py UNIQUE (35KB); guardian.py updated (26KB vs 25KB) |
| **Response Engine** | `Q_Gaudrail_main_candidate` | Updated modules; newer timestamps |
| **Frontend (core JS, CSS, route views)** | `Q_Gaudrail_main_candidate` | Most recent; includes IBM dashboard view (untracked) |
| **API Endpoints (52 routes)** | `Q_Gaudrail_main_candidate` | Superset; includes IBM endpoints; tracked router modifications |
| **Model Bundles** | `Q_Gaudrail_main_candidate` + `Q_Gaudrail_phase3_qv2` | All bundles in main_candidate; phase3_qv2 adds quantum_model_v2_phase3 variant |
| **Datasets (baseline, training)** | Any (all identical) | Shared baseline across all 10 repos |
| **Research Findings (classical validation, quantum advantage, paper)** | `Q_Gaudrail_research` | ONLY location with executed validation experiments and peer-reviewed analysis |
| **Dataset Manifests (benchmark_v1, arm_d)** | `Q_Gaudrail_main_candidate` + `Q_Gaudrail_research` | Manifests in both; data file missing everywhere |
| **Git History** | ALL 10 repos (unified timeline) | Each repo is separate; need unified retrospective for Phase 5 cherry-picking |

---

## 3. Integration Sequence (5 Phases)

### Phase 5A: Foundation & Security (Week 1)
**Goal:** Establish consolidated core with strongest security

| Step | Action | Source | Target | Verification |
|---|---|---|---|---|
| 5A.1 | Snapshot all 10 repos as immutable tags | All repos | `snapshot/phase5a-*` | `git tag -a` |
| 5A.2 | Consolidate package structure (backends/detectors/fusion/pipelines) | main_candidate | main_candidate | Import tests pass |
| 5A.3 | Merge security enhancements (auth.py, pipeline.py, decision.py, token_blocklist.py) | main_candidate | main_candidate | Security tests pass; no regressions |
| 5A.4 | Adopt main_candidate pyproject.toml (latest deps) | main_candidate | main_candidate | `pip install -e .` clean |
| 5A.5 | Add `qiskit_ibm_runtime` as optional dependency | New | main_candidate/requirements-quantum.txt | Import succeeds |
| 5A.6 | Run full security test suite | main_candidate | main_candidate | 328 tests pass |

**Gate 5A:** Security audit clean; all P0 findings (G-01..G-11) remediated or documented.

### Phase 5B: ML & Quantum Core (Week 2)
**Goal:** Integrate strongest ML plugin and quantum backends

| Step | Action | Source | Target | Verification |
|---|---|---|---|---|
| 5B.1 | Merge ML plugin (plugin.py, storage.py) | main_candidate | main_candidate | ML tests pass |
| 5B.2 | Merge quantum backends (qiskit_backend.py, manager.py, pennylane_backend.py, simulator.py) | main_candidate | main_candidate | Quantum tests pass |
| 5B.3 | Adopt top-level fusion package (engine.py, adapters.py) | main_candidate | main_candidate | Fusion tests pass |
| 5B.4 | Include quantum preprocessing.py | main_candidate | main_candidate | Import/usage tests |
| 5B.5 | Include quantum benchmarking/storage updates | main_candidate | main_candidate | Benchmark tests pass |
| 5B.6 | Verify VQC wiring (still not wired — document) | main_candidate | main_candidate | Document as known gap |

**Gate 5B:** Quantum/classical parity tests pass; no provider regressions.

### Phase 5C: IBM Quantum & SDK (Week 3)
**Goal:** Consolidate IBM integration and new SDK capabilities

| Step | Action | Source | Target | Verification |
|---|---|---|---|---|
| 5C.1 | Promote untracked IBM files to tracked: ibm_quantum.py, ibm_quantum_dashboard.js, test_ibm_quantum_integration.py, docs/quantum/hardware/ | main_candidate (untracked) | main_candidate (tracked) | Git status clean |
| 5C.2 | Include SDK client.py (NEW) and updated guardian.py | main_candidate | main_candidate | SDK tests pass |
| 5C.3 | Document IBM hardware status: "hardware-capable code, not hardware-validated; no QPU jobs executed" | Research findings | main_candidate/docs/ | Architecture docs updated |
| 5C.4 | Add IBM token handling documentation (gitignored, local only) | main_candidate | main_candidate/docs/ | Security review |

**Gate 5C:** IBM endpoints functional in simulation; dashboard loads; tests pass.

### Phase 5D: Frontend, API, Response Engine (Week 4)
**Goal:** Unify user-facing layers

| Step | Action | Source | Target | Verification |
|---|---|---|---|---|
| 5D.1 | Consolidate frontend (28 route views, core JS, IBM dashboard view) | main_candidate | main_candidate | UI loads; all views accessible |
| 5D.2 | Verify API endpoint superset (52 routes + IBM 8) | main_candidate | main_candidate | API contract tests pass |
| 5D.3 | Merge response engine updates | main_candidate | main_candidate | Response tests pass |
| 5D.3 | Diff and reconcile inference_panels.js across all repos | All repos | main_candidate | Single version |

**Gate 5D:** E2E tests pass; frontend build clean.

### Phase 5E: Research Integration, Model Registry, Dataset Authority (Week 5)
**Goal:** Incorporate research findings; finalize data/model provenance

| Step | Action | Source | Target | Verification |
|---|---|---|---|---|
| 5E.1 | Archive research workspace artifacts (classical validation, quantum advantage, paper drafts, peer review, ML audit, citations) | Q_Gaudrail_research | main_candidate/research_archive/ | Immutable archive |
| 5E.2 | Extract key findings into architecture docs: ML weakness (recall 0.30), quantum no-advantage, layer attribution, degradation floor behavior | Research findings | main_candidate/docs/architecture/ | Decision records |
| 5E.3 | Consolidate model bundles: all 7 from main_candidate + phase3_qv2 variant | main_candidate + phase3_qv2 | main_candidate/artifacts/ | SHA256 verified |
| 5E.4 | Document model provenance gaps: campaign_model_v2 (no matching training run), quantum bundles (unclear training) | Phase 2/3 findings | main_candidate/docs/provenance/ | Honest documentation |
| 5E.5 | Consolidate dataset manifests; document benchmark_v1 as MISSING (manifest only) | main_candidate + research | main_candidate/data/manifests/ | No fabricated data |
| 5E.6 | Resolve 27117 vs 27017 port config; update all .env.example | Owner decision | main_candidate/.env.example | Consistent config |
| 5E.7 | Decide on embedded MongoDB dirs: recover to staging for ops history OR archive | Owner decision | main_candidate/ | Documented decision |
| 5E.8 | Unified git history: extract commits from all 10 repos; create retrospective timeline | All 10 repos | main_candidate/docs/history/ | Complete timeline |

**Gate 5E:** All provenance documented; no unverified claims; architecture reflects research reality.

---

## 4. Owner Decisions Required (Before Phase 5 Start)

| Decision ID | Question | Options | Recommendation |
|---|---|---|---|
| D-001 | Promote untracked IBM files to tracked in main_candidate? | A) Yes, all<br>B) Yes, endpoints + tests only<br>C) No, keep as development branch | **A** — Active development belongs in consolidation |
| D-002 | Complete 87-change package refactor or snapshot current state? | A) Complete refactor (resolve _init__.py conflicts)<br>B) Snapshot current state (accept partial)<br>C) Revert to legacy adapters/ | **A** — Refactor is 90% done; complete it |
| D-003 | Recover embedded MongoDB dirs (214MB + 216MB) to staging DB for ops history? | A) Yes, recover to staging (not training)<br>B) No, archive as-is<br>C) Delete (not needed) | **A** — 51 unique prompts from 27117-era recoverable |
| D-004 | Resolve 27117 vs 27017 port conflict? | A) Standardize on 27017 (live)<br>B) Keep 27117 reserved; document<br>C) Use 27017 for MongoDB, 8000 for API | **C** — Matches live reality |
| D-005 | Retrain campaign_model_v2 with full provenance? | A) Yes, retrain with tracked data<br>B) No, document gap and ship as-is<br>C) Use arm_d (6269 rows) for fresh training | **C** — arm_d is verified, labeled, file-based |
| D-006 | Include benchmark_v1 in dataset registry despite missing data file? | A) Yes, with MISSING flag<br>B) No, exclude until recovered<br>C) Regenerate from source datasets | **A** — Manifest exists; flag honestly |
| D-007 | Add qiskit_ibm_runtime to requirements (optional)? | A) Yes, optional dependency<br>B) No, keep simulation-only<br>C) Add with hardware extras group | **A** — Enables hardware path when available |
| D-008 | Archive or integrate Q_Gaudrail_research workspace? | A) Full archive under research_archive/<br>B) Integrate findings only<br>C) Both | **C** — Archive raw data; integrate findings |

---

## 5. Risk Register & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| IBM untracked files have syntax errors | Medium | High | Promote in isolated branch first; run tests before merge |
| Package refactor breaks imports | Medium | High | Complete refactor in Phase 5A; run full test suite |
| Quantum backend merge causes provider failures | Low | High | Phase 5B isolation; provider contract tests |
| Model bundle SHA256 mismatches after consolidation | Low | Medium | Verify all bundles pre/post integration |
| benchmark_v1 data file never found | High | Medium | Document as MISSING; do not fabricate |
| Git history unification reveals conflicts | Medium | Low | Timeline only; no code merges from history |
| Research findings contradict shipped code | Medium | High | Architecture docs must reflect research reality honestly |
| 27117 port config causes deployment failures | High | High | Resolve in Phase 5E before any deployment |

---

## 6. Success Criteria (Phase 5 Complete When)

- [ ] All 10 repos snapshotted as immutable tags
- [ ] Main_candidate has strongest implementation of every subsystem
- [ ] All 328+ tests pass (including new IBM, deployment tests)
- [ ] Security P0 findings remediated or documented with owner acceptance
- [ ] IBM hardware status honestly documented (no QPU validation claims)
- [ ] Model registry complete with provenance documentation
- [ ] Dataset authority established (file-based; benchmark_v1 flagged MISSING)
- [ ] Port configuration consistent (27017 MongoDB, 8000 API)
- [ ] Unified git retrospective timeline created
- [ ] Research workspace archived; key findings integrated into architecture docs
- [ ] No fabricated data, no unverified claims, no deleted history
- [ ] Architecture documentation reflects actual system (not aspirational)

---

## 7. Phase 6+ Dependencies

This strategy assumes Phase 5 produces a **verified, tested, honestly-documented consolidation** that Phase 6 (deployment hardening), Phase 7 (observability/production readiness), Phase 8 (security certification), and Phase 9 (release) can build upon.

**No additional phases created.** Original nine-phase roadmap preserved.

---

## 8. Preservation Commitment

Throughout Phase 5:
- **No source project deleted, moved, or overwritten** — all 10 repos preserved
- **No git history rewritten** — snapshots are immutable tags
- **No database modifications** — read-only throughout
- **No unverified code promoted** — each integration step gated by tests
- **Research workspace fully archived** — raw data, drafts, figures preserved
- **Recovery artifacts preserved** — patches, bundles, manifests untouched

---

## 9. Next Steps

1. **Owner reviews and approves** Decisions D-001 through D-008
2. **Owner confirms** Phase 5 sequence and success criteria
3. **Phase 5A begins** with repository snapshots
4. **Weekly sync** on integration progress and blockers
5. **Phase 5E complete** → Phase 6 initiation

---

**Prepared by:** Phase 4.1 Targeted Discovery  
**Evidence Base:** IMPLEMENTATION_ORIGIN_MATRIX.csv, UNRESOLVED_DISCOVERY_REGISTER.csv, PHASE_2/3_WORKSPACE_WIDE_SUPPLEMENT.md, 00A-00E reports