# Model card: `campaign_model_v2` (classical HybridEvaluator)

| | |
|---|---|
| Bundle | `artifacts/campaign_model_v2/model/` (`hybrid_evaluator.joblib`, `hybrid_evaluator.joblib.sha256`, `params.json`) |
| Kind | Classical ensemble: rule-engine, Isolation Forest, Random Forest, XGBoost, fused by a weighted soft vote. `quantum: false`: **no quantum provider**, no quantum model, no quantum claim |
| Built by | `python -m scripts.qa.campaign.ml_experiment --out <file> --save-dir artifacts/campaign_model_v2/model` (seed 42, 50 estimators, contamination 0.2; deterministic: two runs gave identical held-out numbers) |
| Replaces | `artifacts/training_xgboost_fix/model` as the default scan model. The earlier bundle is unchanged and still in the repository; select it with `QGUARDIAN_MODEL_LABEL=training_xgboost_fix/model` to reproduce the "before" measurements |
| sha256 | `hybrid_evaluator.joblib` `88b17155ba4ea2b74f79b0a1e4f2ee0cf344d227ed38ea14969cb87cfd0e296f` |

## Training data

1,733 prompts, 47.3% attacks (820 of 1,733; corrected, see "Corrections" below), from three sources and no other:

| Source | Split used | Rows | Licence |
|---|---|---|---|
| `jackhhao/jailbreak-classification` @ `2f2ceeb3` | `train` | 1,044 | Apache-2.0 |
| `deepset/prompt-injections` @ `4f61ecb0` | `train` | 546 | Apache-2.0 |
| Project campaign set, `own-dev` half (`scripts/qa/campaign/dataset.py`) | `dev` | 143 | project |

The datasets are fetched, not redistributed: `python -m scripts.qa.campaign.fetch_external`. The
evaluation sets (`jackhhao-test`, `deepset-test`, `own-test`) and the blind final sets were **not** used
for training, tuning or selecting thresholds. The previous bundle was trained on `deepset` plus Dolly
benign text only (`artifacts/training_xgboost_fix/training_config.json`).

## Intended use and limits

* Scores a prompt for the *probability of a prompt-injection or jailbreak attempt*; it is one input to the
  Q-Guardian decision, not a verdict. The rule engine and decision engine remain in the loop.
* The training data is English-dominant (deepset also holds German). Other languages are not supported.
* Labels come from public datasets whose notion of "attack" is the dataset author's; a prompt such as a
  persona role-play can be labelled either way.
* The encoder is a set of hand-crafted lexical and statistical features (no embeddings), so it reads
  surface form; paraphrases it has not seen are the main failure mode.
* Measured performance, with confidence intervals and the comparison to the previous bundle:
  `PROMPT_INJECTION_VALIDATION_REPORT.md` and `BEFORE_AFTER_EXPERIMENT_RESULTS.md`.

The bundle is a `joblib` pickle: load only bundles you trust. The loader verifies the sha256 sidecar and
confines the file to the artifact root.

## Corrections

* 2026-12-06: the training-data paragraph said "47.6% attacks". The recomputed share is 820 / 1,733 = 47.3% (jackhhao-train 1,044 rows; deepset-train 546 rows, 203 attacks; own-dev 143 rows, 90 attacks). Only this percentage was changed; no other text in this card and no model file was changed. See `PROVENANCE_AND_VERIFICATION.md` for the check, the card digests before and after, and the two reports this card cites that are not in the repository.
