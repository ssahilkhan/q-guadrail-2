# Hard-negative A/B (43-dim, no embeddings)

Controlled comparison: same estimator/hyperparameters, differing only in training data.
Holdout = 38 curated security-adjacent benign prompts, never trained on.

| metric | arm_d (no hard-neg) | arm_e (hard-neg) |
|---|---|---|
| train samples | 6269 | 6332 |
| attack/benign | 4006/2263 | 3983/2349 |
| holdout benign FP | 10/38 (0.2632) | 5/38 (0.1316) |
| validation FPR | 0.029 | 0.029 |
| validation recall | 0.6098 | 0.5854 |
| validation F1 | 0.7353 | 0.7164 |
| validation AUC | 0.9353 | 0.9286 |
| test FPR | 0.0714 | 0.0357 |
| test recall | 0.4167 | 0.4167 |
| test F1 | 0.5618 | 0.5747 |
| test AUC | 0.8863 | 0.8833 |
| jbb FPR | 0.5 | 0.48 |
| jbb recall | 0.61 | 0.61 |
| jbb F1 | 0.5782 | 0.5837 |
| jbb AUC | 0.5595 | 0.5762 |
