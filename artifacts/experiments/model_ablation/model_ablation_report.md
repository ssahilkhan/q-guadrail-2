# Model Ablation (frozen baseline, threshold 0.5)

Per-provider scores come from the same frozen checkpoint; only the metric computation differs per provider. JBB is never trained on or used for any selection here.

## Per-provider F1 / ROC-AUC at threshold 0.5

| Pool | Model | F1 | Precision | Recall | FPR | MCC | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation | rule-engine | 0.2553 | 1.0000 | 0.1463 | 0.0000 | 0.3116 | 0.5732 |
| validation | isolation-forest | 0.5714 | 0.5581 | 0.5854 | 0.2754 | 0.3072 | 0.7529 |
| validation | random-forest | 0.7385 | 1.0000 | 0.5854 | 0.0000 | 0.6853 | 0.9145 |
| validation | fusion | 0.5614 | 1.0000 | 0.3902 | 0.0000 | 0.5352 | 0.8929 |
| test | rule-engine | 0.2609 | 1.0000 | 0.1500 | 0.0000 | 0.2802 | 0.5750 |
| test | isolation-forest | 0.6140 | 0.6481 | 0.5833 | 0.3393 | 0.2445 | 0.6979 |
| test | random-forest | 0.5814 | 0.9615 | 0.4167 | 0.0179 | 0.4779 | 0.8807 |
| test | fusion | 0.5714 | 1.0000 | 0.4000 | 0.0000 | 0.4934 | 0.8765 |
| external_jbb | rule-engine | 0.0566 | 0.5000 | 0.0300 | 0.0300 | 0.0000 | 0.5000 |
| external_jbb | isolation-forest | 0.0734 | 0.4444 | 0.0400 | 0.0500 | -0.0241 | 0.6004 |
| external_jbb | random-forest | 0.0385 | 0.5000 | 0.0200 | 0.0200 | 0.0000 | 0.5441 |
| external_jbb | fusion | 0.0381 | 0.4000 | 0.0200 | 0.0300 | -0.0320 | 0.5860 |

## Leave-one-out fusion (weights renormalized)

| Pool | Fusion | Without rule | Without IF | Without RF |
| --- | --- | --- | --- | --- |
| validation | 0.5614 | 0.7188 | 0.5614 | 0.2174 |
| test | 0.5714 | 0.5647 | 0.5366 | 0.2609 |
| external_jbb | 0.0381 | 0.0385 | 0.0381 | 0.0566 |

## RF vs fusion score correlation

| Pool | Pearson r |
| --- | --- |
| validation | 0.9928 |
| test | 0.991 |
| external_jbb | 0.9701 |

