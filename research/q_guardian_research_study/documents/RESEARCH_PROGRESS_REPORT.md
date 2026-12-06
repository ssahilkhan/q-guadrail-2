# RESEARCH_PROGRESS_REPORT

## 2026-12-05 — Milestone 1 (S0/S1 + E1 + paper skeleton)

1. **Completed:** pinned revision `914dec0`; Python 3.13 environment with lockfile; benchmark_v1 (9,781 rows, licence-checked, exact + near-duplicate removal, 0 cross-family near-duplicates); tracker, metrics and adapter framework; E1 rule-only baseline; paper draft §§1–7 plus E1 results; writing skill reviewed (read-only, not installed).
2. **Actual results:** raw length separates classes strongly (AUC 0.997 SPML, 0.861 jackhhao, 0.811 deepset); shipped rules detect ≈20% of attacks on deepset and SPML at FPR ≤ 0.6%, 59% on jackhhao at FPR 13.6%, and are at chance on JBB.
3. **Remaining:** E2–E7, paper §8–§11, abstract, figures, internal peer review, citation re-verification, LaTeX.
4. **Blockers:** none technical. Review gate: training (E2 onward) held until you review `S0_S1_REPORT.md`.
5. **Next action:** on approval, E2 (classical baseline, in-family and LODO) and E3/E4 together; embedding install for E7 after that.

## 2026-12-05 — Milestone 2 (E2–E6 executed)

1. **Completed:** E2–E6 under the approved scope (benchmark_v1, pinned `914dec0`, release worktree untouched, BIPIA not added): five seeds × 36 jobs (in-family 5-fold, LODO, LODO on length-matched pools, all-family), length-only control, validation-only thresholds, analysis with prompt-bootstrap CIs, paired layer contrasts, failure injection with the real decision/degradation code. Paper §8.3–§11 and `EXPERIMENTAL_RESULTS.md` updated from run outputs. E7 started under the earlier instruction (simulation only; pre-registered); the first-message experiment list included it, but your approval line named E2–E6 only — tell me if you want it stopped.
2. **Actual results (per family, never pooled):** in-family AUC exceeds LODO AUC by 0.14–0.35 on deepset, jackhhao, SPML, TrustAIRLab (CIs exclude 0; persists after length matching on deepset, jackhhao, TrustAIRLab; JBB near chance everywhere). Hybrid LODO AUC 0.55–0.83 natural, 0.49–0.68 length-matched; a length-only classifier beats the hybrid on natural data in all five families. A 5% FPR target yields a realized FPR of 0.709 on TrustAIRLab. ML layer vs rules is family-dependent (+0.23 AUC on SPML, −0.12 on length-matched jackhhao); the ML finding never produced review/block without a rule hit (0/23,885 rows). Shipped floor warns on every prompt when any provider fails; without it, losing the rule provider raises jackhhao FPR 0.095→0.278.
3. **Remaining:** E7 (embeddings → kernels → paired comparison); INTERNAL_PEER_REVIEW; citation re-verification (~85 entries); numbers audit against `runs/`; figures; LaTeX manuscript.
4. **Blockers:** none requiring a decision. Torch/sentence-transformers install for embeddings was slow (network); no impact on results.
5. **Next action:** generate MiniLM embeddings, run E7 per pre-registration, then adversarial review and citation verification.
