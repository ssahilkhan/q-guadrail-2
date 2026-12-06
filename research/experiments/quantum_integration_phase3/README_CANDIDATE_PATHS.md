# Read first: model names in this folder vs this worktree

The Phase 3 scripts and the verification report were written in the isolated worktree
`Q_Gaudrail_phase3_qv2`, where the verified model lives at `artifacts/quantum_model_v2/`.

In `release/main-candidate` the verified model is stored as
**`artifacts/quantum_model_v2_phase3/`** (byte-identical copy, same SHA-256 sums).

`artifacts/quantum_model_v2/` in this worktree is a **different model** created by a separate session
(5 features, 32 shots, a normalised input-range feature map). It is **not** the model evaluated in
`QUANTUM_PHASE3_VERIFICATION.md` and has no verified evaluation report.

So every `quantum_model_v2` path inside the copied scripts (`verify_reload.py`, `score_models.py`,
`analyze.py`, `qml_cold_check.py`, `api_integration.py`) and in the report refers to the verified model,
which is `quantum_model_v2_phase3` here. Do not run those scripts unchanged in this worktree: they would
silently score the other model. `train_quantum_v2.py` refuses to write into a non-empty output directory,
so it cannot overwrite either model.

Import check for this worktree: `data/candidate_import_verification.json`.
