# Q-Guardian research study — curated copy

This folder is a curated, hash-verified **copy** of part of the original research workspace (`D:\Projects\Quantum\Q_Gaudrail_research`, not a git repository). The original is preserved in full and unmodified; see `ORIGINAL_WORKSPACE.md`. Nothing here is an operational instruction for running Q-Guardian: use `README.md` and `docs/Q_GUARDIAN_CURRENT_ARCHITECTURE.md` at the repository root for that.

## Read this first: what these results are, and are not

* **Different code and data than the release evidence.** The E1–E7 experiments and the audits ran against a pinned code snapshot (commit `914dec0`, an ancestor of this release) and earlier worktrees, on a benchmark assembled from public datasets. The Phase 3 holdout evidence under `research/experiments/quantum_integration_phase3/` used the `quantum_model_v2_phase3` model on a different 520-prompt holdout. **Never combine numbers across them.**
* **The paper is a draft.** `paper/Q-Guardian_paper_DRAFT.pdf` and `PAPER_DRAFT.md` are drafts; `documents/READINESS_REPORT.md` and `documents/INTERNAL_PEER_REVIEW.md` record their status and open issues. Read them before quoting anything.
* **Simulator only, no quantum advantage.** All quantum results are classical simulation. No hardware was used and no quantum advantage is claimed.
* **Metrics are not interchangeable.** AUROC is not accuracy; check each table's own definition.
* **E7 record includes an aborted run.** `experiment_runs/20261205_191236_E7_qkernel_infam/ABORTED.txt` is kept deliberately; the later E7 runs are the ones analysed.

## Layout

| Folder | Content | Original location |
|---|---|---|
| `documents/` | study documents: feasibility, literature review draft, experiment tracker and results, numbers audit, citation verification notes, peer review, E7 preregistration and provenance, figures | `research/` |
| `paper/` | LaTeX source, bibliography, vector figures, build verification, PDF draft | `paper/` (without `build/`) |
| `framework/` | experiment, analysis and audit scripts | `framework/` |
| `experiment_runs/` | metrics, metadata and summary tables of E1–E7 runs | `runs/` (without `*.parquet`) |
| `classical_validation/` | classical-engine validation: preregistration, findings, failure cases, hand-authored 100-prompt set, scripts | `classical_validation_20261204_145307/` (without `raw/`) |
| `ml_contribution_audit/` | audit of how much the ML layer contributes to decisions | `ml_contribution_audit_20261204_151222/` |
| `quantum_advantage/` | quantum-vs-classical experiment plan, findings, result tables, plots, scripts, a synthetic authored corpus | `quantum_advantage_20261204_113402/` (without `raw/` and one CSV, see below) |
| `data_manifests/` | dataset manifests and small derived tables | `data/` and `data_raw/` |
| `e1_e5_quantum_experiments/` | experiments E1 to E5: tables, figures, scripts, findings (28 files) | a side worktree (`Q_Gaudrail_research_qexp_20261204_111357`) |
| `side_worktree_reports/` | fusion/rule-engine investigation and the Phase 2 quantum verification report; see its `PROVENANCE.md` | side worktrees `Q_Gaudrail_unified`, `Q_Gaudrail_phase2_verification` |
| `CURATED_FILES.sha256` | SHA-256 of every copied file in this folder (not of the four documents written for the release: `README.md`, `EXTERNAL_DATA.md`, `ORIGINAL_WORKSPACE.md`, `side_worktree_reports/PROVENANCE.md`) | |

Scripts in `framework/` and the audit folders refer to the original workspace layout (`data_raw/`, `data/`, `runs/`). They document what was run; re-running them requires the datasets (`EXTERNAL_DATA.md`) and a recreated workspace.

## Deliberately not included, and why

See `ORIGINAL_WORKSPACE.md` section 3 (third-party text, derived data, size, tooling, duplicates).
