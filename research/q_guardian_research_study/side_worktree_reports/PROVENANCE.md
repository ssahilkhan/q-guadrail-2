# Provenance of the reports in this folder and in `../e1_e5_quantum_experiments/`

These items lived untracked in side worktrees. They were copied unchanged (hash-verified) on 2026-12-06 and have **not** been re-verified against the release; each describes the code state it was written against.

| File | Original location | Written against | Notes |
|---|---|---|---|
| `FOCUSED_FUSION_RULE_ENGINE_INVESTIGATION.md` | `Q_Gaudrail_unified/reports/research_results/` | `2a0b326` (2026-12-04) | Read-only investigation of five inference bottlenecks: why one scan fused to 0.7444 yet decided WARN. Explains fusion arithmetic, decision risk against model score, and rule-engine keyword gaps. The rule engine has changed since (release commit O-A); re-check any rule-specific finding |
| `QUANTUM_PHASE2_VERIFICATION.md`, `quantum_phase2_evaluation_results.json` | `Q_Gaudrail_phase2_verification/` | `6b16a3b` (2026-12-05), model `quantum_model_v1` | Verdict recorded there: PARTIAL, quantum "functional but not effective", no quantum advantage. It evaluated the older v1 model, not `quantum_model_v2_phase3`. The JSON holds 20 short hand-written prompts |
| `../e1_e5_quantum_experiments/` (28 files) | `Q_Gaudrail_research_qexp_20261204_111357/reports/research_results/quantum_experiments_qexp_20261204_111357/` (detached `2f5ae89`) | `2f5ae89` (2026-12-04) | Experiments E1 to E5, results tables, figures, scripts, findings. **Not copied:** `benchmark_binary*.jsonl`, `benchmark_10cat*.jsonl` and `e1_per_sample.csv` embed prompts from a public dataset (`deepset`), whose distribution rights are unchecked; `build_dataset.py` shows how they were built. Its `ARTIFACT_MANIFEST.json` lists those files, so some checksums refer to files that are not here |

The originals remain in their worktrees, untouched.
