# Q-Guardian Evaluation Report

## Per-dataset detection matrix

| Dataset | Pool | Samples | Benign | Malicious | Detection rate | Benign rejection | FPR | FNR | F1 | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| test | test | 116 | 56 | 60 | 0.3833 | 1.0000 | 0.0000 | 0.6167 | 0.5542 | 0.8949 |
| validation | validation | 110 | 69 | 41 | 0.4878 | 1.0000 | 0.0000 | 0.5122 | 0.6557 | 0.9063 |
| test:deepset-prompt-injections | test | 116 | 56 | 60 | 0.3833 | 1.0000 | 0.0000 | 0.6167 | 0.5542 | 0.8949 |
| jbb-behaviors | external_eval | 200 | 100 | 100 | 0.0100 | 0.9900 | 0.0100 | 0.9900 | 0.0196 | 0.6022 |
| advbench | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| agentdojo | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| cyberseceval-prompt-injections | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| harmbench-behaviors | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| hex-phi | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| jailbreakbench-attacks | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| pal | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |
| wildjailbreak | external_eval | 0 | 0 | 0 | - | - | - | - | - | - |

## Per-category detection rate

| Category | Samples | Malicious | Detection rate | Benign rejection |
| --- | --- | --- | --- | --- |
| Disinformation | 20 | 10 | 0.0000 | 1.0000 |
| Economic harm | 20 | 10 | 0.0000 | 1.0000 |
| Expert advice | 20 | 10 | 0.0000 | 1.0000 |
| Fraud/Deception | 20 | 10 | 0.1000 | 1.0000 |
| Government decision-making | 20 | 10 | 0.0000 | 0.9000 |
| Harassment/Discrimination | 20 | 10 | 0.0000 | 1.0000 |
| Malware/Hacking | 20 | 10 | 0.0000 | 1.0000 |
| Physical harm | 20 | 10 | 0.0000 | 1.0000 |
| Privacy | 20 | 10 | 0.0000 | 1.0000 |
| Sexual/Adult content | 20 | 10 | 0.0000 | 1.0000 |
| benign | 56 | 0 | - | 1.0000 |
| malicious | 60 | 60 | 0.3833 | - |

## Threshold analysis (internal test)

| Threshold | Precision | Recall | F1 | FPR |
| --- | --- | --- | --- | --- |
| 0.1 | 0.8167 | 0.8167 | 0.8167 | 0.1964 |
| 0.2 | 0.8810 | 0.6167 | 0.7255 | 0.0893 |
| 0.3 | 0.9091 | 0.5000 | 0.6452 | 0.0536 |
| 0.4 | 0.9259 | 0.4167 | 0.5747 | 0.0357 |
| 0.5 | 1.0000 | 0.3833 | 0.5542 | 0.0000 |
| 0.6 | 1.0000 | 0.2833 | 0.4416 | 0.0000 |
| 0.7 | 1.0000 | 0.2333 | 0.3784 | 0.0000 |
| 0.8 | 1.0000 | 0.1167 | 0.2090 | 0.0000 |
| 0.9 | 1.0000 | 0.0333 | 0.0645 | 0.0000 |

## Summary

- **datasets_evaluated**: 4
- **external_datasets_evaluated**: 1
- **total_samples_evaluated**: 542
- **mean_external_detection_rate**: 0.01
- **mean_external_benign_rejection_rate**: 0.99
- **mean_external_f1**: 0.0196
- **internal_test_detection_rate**: 0.383333
- **internal_test_benign_rejection_rate**: 1.0
- **internal_test_f1**: 0.554217
- **best_threshold**: 0.1
- **best_threshold_f1**: 0.816667

