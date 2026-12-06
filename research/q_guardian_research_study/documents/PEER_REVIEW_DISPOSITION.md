# PEER_REVIEW_DISPOSITION

Disposition of `INTERNAL_PEER_REVIEW.md` (verdict: major revision) as of 2026-12-05. "Text" = wording/caveat added to `PAPER_DRAFT.md`; "Analysis" = needs a new computation that has NOT been run. Reviewer claims were spot-checked against code and data first (CAP=600 sampling, B=200/400 bootstraps, "fixed in advance" string, lodo_lm sign flip −0.062, floor logic in the pinned decision code, rule findings kept in the cascade by `analyze_e2e6.py`): all confirmed.

| # | Sev | Finding | Done | Still open |
|---|---|---|---|---|
| 1 | BLOCKING | retrained ML not stated in abstract/conclusion | Text: abstract, §11 now say classifiers were retrained, shipped model file not evaluated | Reference run of the shipped pickle on the special sets (Analysis); relabel "shipped" in Table 9 text of the generator |
| 2 | BLOCKING | floor result is a code identity; drop_rule keeps findings; 0.278 is a score-level number | Text: abstract, §3 RQ3, §8.5, §10, §11 reworded; Table 11 (0.17→0.33) quoted; audit rows added | Scenario with rule findings also removed (Analysis); verify weight renormalisation in the shipped failure path (source reading) |
| 3 | MAJOR | H2 on AUC not recall, asymmetric ablation, one training scheme, multiplicity | Text: §8.4 caveats (asymmetry, deepset sign flip under length-matched training, no multiplicity); "fixed in advance" removed from Table 15 note and generator | Symmetric (equal-weight) ablation; recall at matched realized FPR (Analysis) |
| 4 | MAJOR | LODO conflates task shift and within-family leakage | Text: §9(e), §10 limitations | Same-task LODO; within-family near-duplicate audit (Analysis). Title still says "Leakage-Controlled": **owner decision** |
| 5 | MAJOR | length-only > hybrid is AUC only | Text: "AUC" qualifiers in abstract, §8.3, §9, §11; §9(f) length-correlated features | Hybrid with length-correlated features removed (Analysis) |
| 6 | MAJOR | length matching: n, single draw, residual SPML signal, pool-shrink confound | Text: §8.1, §8.3(iii), pool-shrink caveat, §10 | ≥20 matching draws; size-matched natural control (Analysis) |
| 7 | MAJOR | 71% FPR cherry-picked; no in-family control; TrustAIRLab explanation untraced | Text: abstract gives 0.000–0.709; §8.2 explanation hedged | In-family control in text; inspect matched rules on TrustAIRLab (Analysis) |
| 8 | MAJOR | CIs prompt-only; 200/400 vs stated 1,000 resamples | Text: §6.4 states actual counts and what is resampled; §10 | Re-run with ≥1,000 and add seed SDs (Analysis) |
| 9 | MAJOR | "rules stable" contradicts E1 | Text: §9 reworded (unfitted ≠ stable) | — |
| 10 | MAJOR | E7 framing and pre-registration gaps | `E7_PROVENANCE.md` records hashes/timestamps; gaps listed | Amendment needs the owner's decision **before** unblinding; not made |
| 11 | MINOR | hybrid / ML-fusion / rules term drift | — | Define once, add -score/-cascade suffixes |
| 12 | MINOR | "0 of 23,885" is an identity | Text: abstract now says it follows from the §5 bound | Optionally move to §5 |
| 13 | MINOR | "class-balanced" wording | Text: §6.1 corrected | — |
| 14 | MINOR | geometric difference cited to Thanasilp | Text: §6.3 now cites Huang2021 for it | — |
| 15 | MINOR | reproducibility/provenance | `E7_PROVENANCE.md`, tooling record in `paper/README_BUILD.md` | Archive/DOI; HF model revision hash not recorded |
