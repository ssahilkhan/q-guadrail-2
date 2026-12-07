# Phase 3 — 13 Gap Register and Priority Analysis

Status: COMPLETE. Machine-readable: `gap_register.csv`. These are recorded as future subtasks (3.x) — **no fixes performed in Phase 3**.

## Severity model

- **P0** — integrity/security or claims-integrity blockers; must resolve before any "hardware validated"/"production-ready" claim.
- **P1** — functional correctness; feature broken or not reproducible.
- **P2** — hygiene/drift; correctness-of-metadata, docs, config.

## Register

| ID | Severity | Gap | Evidence | Impact | Suggested subtask |
|---|---|---|---|---|---|
| G-01 | P0 | No real IBM hardware job evidence anywhere | docs say not run; no job id/counts | cannot claim QPU validation | 3.1 run authorized IBM job OR formally declare unvalidated |
| G-02 | P0 | IBM experiment history not persisted (in-memory only) | `ibm_quantum.py` placeholder | hardware provenance lost on restart | 3.2 add Mongo persistence |
| G-03 | P0 | Undeclared dep `qiskit_ibm_runtime` | pyproject | hardware path fails in clean install | 3.3 declare extra |
| G-04 | P0 | Global analysis-history exposure | `analysis.py` list unscoped | cross-user data read | 3.4 scope by user/tenant |
| G-05 | P1 | IBM dashboard `U.flashMessage` undefined | 9 sites | feedback handlers throw | 3.5 use U.toast |
| G-06 | P1 | IBM UI `measure` gate rejected by converter | dashboard vs `_dict_to_quantum_circuit` | submissions 400 | 3.6 align contract |
| G-07 | P1 | Package-consolidation refactor incomplete | dirty tree | non-reproducible HEAD | 3.7 finish + commit |
| G-08 | P1 | IBM endpoints/dashboard/test untracked | git status | not in release commit | 3.8 commit feature set |
| G-09 | P1 | qv2 bundle + preprocessing unintegrated | `phase3_qv2` worktree | quantum model not in main | 3.9 integrate/verify |
| G-10 | P1 | phase2 sdk/response engine absent from main | worktree audit | missing engine functionality | 3.10 reconcile |
| G-11 | P0 | Legacy unsafe loader reachable via `__init__` | `models/loading.py` export | unsafe unpickle | 3.11 remove/deprecate |
| G-12 | P1 | Undeclared deps `sentence_transformers`, `scipy` | imports | clean install breaks | 3.12 declare extras |
| G-13 | P1 | VQC not wired into scans | no registration | capability unused | 3.13 wire or document |
| G-14 | P1 | No ground-truth labels in any DB | Phase 2 | no supervised in-DB data | 3.14 label/import |
| G-15 | P2 | DB port conflict `.env` 27117 vs live 27017 | Phase 2 | app can't connect as shipped | 3.15 fix config |
| G-16 | P2 | CI Mongo 27018 vs 27017 | workflows | CI drift | 3.16 align |
| G-17 | P2 | API port 8080 (`run.py`) vs 8000 | run.py | inconsistency | 3.17 align |
| G-18 | P2 | CHANGELOG 1.1.0 vs 2.0.0 | CHANGELOG | release drift | 3.18 update |
| G-19 | P1 | Token persisted to `.env`/env | save endpoint | durable secret | 3.19 use secret store |
| G-20 | P1 | `ci/repair-pr-checks` unmerged | branch | CI fix not in main | 3.20 merge/close |
| G-21 | P2 | Framework adapters stubs | `adapters/*` | not functional | 3.21 implement/defer |
| G-22 | P2 | benchmark_v1 data file missing | manifest only | unverifiable dataset | 3.22 reconstruct |
| G-23 | P2 | `AUTHZ_MODE` docstring says report | `http_auth.py:4` | misleading | 3.23 fix docstring |
| G-24 | P2 | Unbounded in-memory IBM job store | `_store` | memory/durability | 3.24 cap |
| G-25 | P2 | Frontend observability interval leak | observability.js | minor leak | 3.25 cleanup hook |
| G-26 | P2 | IBM `job-cancel` not in UI | dashboard | feature hidden | 3.26 add control |
| G-27 | P2 | `.env.example` missing IBM token | example | setup gap | 3.27 document |
| G-28 | P2 | Docs claim illustrative as real risk | hardware docs | claims integrity | 3.28 clarify labels |

## Sequencing recommendation

1. **Integrity/claims first**: G-01, G-11, G-04 (and G-02 persistence) — do not assert hardware validation or ship the unsafe loader path.
2. **Functional unblock**: G-05, G-06, G-03, G-12 (make IBM path and clean install actually work).
3. **Reproducibility**: G-07, G-08, G-09, G-10, G-20 (commit/integrate working tree).
4. **Config/quality**: remaining P2s.

## Provenance integrity note

All G-01/G-02/G-24 items must preserve the hardware/simulator distinction. A future hardware run must capture: job id, backend name, shots, submission/result timestamps, `execution_kind=hardware`. Anything less must be reported as not performed.
