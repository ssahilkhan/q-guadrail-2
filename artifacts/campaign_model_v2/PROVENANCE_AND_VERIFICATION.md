# `campaign_model_v2` — provenance and verification record

Added 2026-12-06 during release-blocker remediation. It supplements `MODEL_CARD.md` (one figure corrected, see section 3) and records what was independently checked, what was not, and where the model card is inaccurate or incomplete.

## 1. What is shipped

| File | Bytes | SHA-256 |
|---|---|---|
| `model/hybrid_evaluator.joblib` | 2,309,711 | `88b17155ba4ea2b74f79b0a1e4f2ee0cf344d227ed38ea14969cb87cfd0e296f` |
| `model/hybrid_evaluator.joblib.sha256` (sidecar, 64 bytes) | 64 | matches the joblib digest |
| `model/params.json` | 492 | `eabca7c583682ed6d5adfeef35d1b89af12a4dcaff9e2f37340bebe3b6e2ecb3` |
| `MODEL_CARD.md` (corrected 2026-12-06, see section 3) | 3,253 | `78715a4e098522ad8d1c9621d323a29f26630359afec77d87622ac9ae1522ab0` (before the correction: 2,734 bytes, `f0791049642e74131226629f3a3b89345fa9f054b8a5abee392880b7d80654bc`) |

Total 2.3 MB. It is small enough to commit, so it is part of the repository: **a clean clone gets the default model without any download.** `scripts/ops/provision_model_bundle.py` pins the same two digests and is the recovery path (`--source <trusted dir>` to restore, `--check` to verify). `tests/unit/test_default_model_bundle.py` fails, never skips, if the bundle is missing, altered, or does not load.

Kind: classical ensemble (rule-engine, isolation-forest, random-forest, xgboost; weighted soft vote). `quantum: false`. Loaded with `quantum_status = absent`. It contains no quantum provider.

## 2. Checks performed (this task)

| Check | Result |
|---|---|
| sha256 of the joblib equals the sidecar, the model card, and the digest pinned in `provision_model_bundle.py` | match |
| `params.json` digest equals the pin | match |
| Loads through `HybridEvaluator.load_state(..., require_integrity=True)` | loads; providers = the four classical ones |
| A copy with one appended byte | refused (`pmb.verify` reports it; the loader raises) |
| Same scores as the classical component of `quantum_model_v2_phase3` on 65 holdout prompts (every 8th prompt of the three held-out sets) | maximum absolute difference 0 |
| Training-pool composition recomputed from `scripts.qa.campaign.dataset.load_set` | 1,733 rows (jackhhao-train 1,044; deepset-train 546; own-dev 143), 820 attacks |
| Held-out performance | AUROC 0.923 (95% CI 0.901–0.945), accuracy 0.827 at threshold 0.5, on the independent 520-prompt holdout (`research/experiments/quantum_integration_phase3/data/comparative_evaluation.json`). AUROC and accuracy are different quantities. |

## 3. Discrepancies and gaps in the existing documentation

1. **Attack share (corrected).** The model card said 47.6% attacks. The recomputed pool is 820 / 1,733 = **47.3%** (jackhhao-train 1,044 rows, 527 attacks; deepset-train 546 rows, 203 attacks; own-dev 143 rows, 90 attacks; the Phase 3 training config also records 0.4732). The row counts agree; only the percentage was wrong. **Correction made as its own change:** that one figure in `MODEL_CARD.md` now reads 47.3% (820 of 1,733), and a "Corrections" section at the end of the card records the old value and the date. Nothing else in the card and no model file changed: the three `model/` digests are identical before and after. Card digest before `f0791049…80654bc`, after `78715a4e…2522ab0`.
2. **Missing reports.** The model card cites `PROMPT_INJECTION_VALIDATION_REPORT.md` and `BEFORE_AFTER_EXPERIMENT_RESULTS.md` for measured performance and the before/after comparison. **Neither file exists anywhere in the repository.** The measured performance above comes from the Phase 3 holdout evaluation instead. The before/after comparison against `training_xgboost_fix` was not re-derived here.
3. **Retraining was not repeated.** The card gives the build command (`python -m scripts.qa.campaign.ml_experiment --out <file> --save-dir artifacts/campaign_model_v2/model`) and says two runs were identical. It needs the Hugging Face datasets (`python -m scripts.qa.campaign.fetch_external`, network access). I did not rebuild the bundle, so bit-for-bit reproducibility is **unverified**; integrity is established by the digests above, not by rebuilding.
4. The authorship and date of the original build are not recorded in the card or in git (the directory was untracked).

## 4. If the bundle is ever missing

A clean clone of the release commit contains it. If a deployment copy is damaged, restore the three `model/` files from the release (or any trusted copy) with `python -m scripts.ops.provision_model_bundle --source <dir>`; the script refuses any file whose SHA-256 differs from the pins above. Do not rebuild it casually: a rebuild would produce a different model with different digests and would need its own evaluation.

The joblib file is a pickle. Load only bundles whose digest matches this record.
