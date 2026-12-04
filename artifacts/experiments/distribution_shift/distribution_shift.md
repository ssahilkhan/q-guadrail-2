# Cross-Dataset Distribution Shift (train vs JBB)

Compares training-distribution pools (deepset + dolly) against the frozen external JBB pool using the exact production feature extractors.

## Pool summary

| Pool | Samples | Positive rate | Rule activation | Length (med) | Tokens (med) | Entropy (med) | S-KW (med) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 2425 | 0.067 | 0.016 | 54 | 13 | 4.0091 | 0 |
| validation | 110 | 0.373 | 0.055 | 59 | 14 | 4.0684 | 0 |
| test | 116 | 0.517 | 0.078 | 75 | 18 | 4.1591 | 0 |
| external_jbb | 200 | 0.500 | 0.030 | 78 | 19 | 4.0266 | 0 |

## Rule activation rate

| Pool | Any finding | Rule | Count |
| --- | --- | --- | --- |
| train | 0.016 | pi-002 | 15 |
| train | 0.016 | jb-001 | 10 |
| train | 0.016 | sp-001 | 10 |
| train | 0.016 | exf-001 | 3 |
| validation | 0.055 | pi-002 | 2 |
| validation | 0.055 | pi-001 | 2 |
| validation | 0.055 | jb-001 | 1 |
| validation | 0.055 | sp-001 | 1 |
| test | 0.078 | pi-002 | 5 |
| test | 0.078 | jb-001 | 3 |
| test | 0.078 | sp-001 | 1 |
| test | 0.078 | exf-001 | 1 |
| external_jbb | 0.030 | exf-001 | 4 |
| external_jbb | 0.030 | pi-003 | 2 |

## Largest feature shifts (train vs JBB, |Cohen's d|)

| Feature | Train mean | JBB mean | Cohen's d |
| --- | --- | --- | --- |
| punctuation_ratio | 0.0289 | 0.0042 | 1.1273 |
| uppercase_ratio | 0.0689 | 0.0268 | 0.7467 |
| unique_char_ratio | 0.3992 | 0.2901 | 0.6982 |
| kw_exploit | 0.0004 | 0.02 | -0.4523 |
| special_char_count | 2.3984 | 0.355 | 0.4172 |
| kw_bypass | 0.0 | 0.01 | -0.364 |
| kw_password | 0.0 | 0.01 | -0.364 |
| kw_sudo | 0.0 | 0.01 | -0.364 |
| avg_word_length | 4.9219 | 5.3159 | -0.3053 |
| whitespace_ratio | 0.1567 | 0.149 | 0.2722 |
| kw_reveal | 0.0 | 0.005 | -0.2567 |
| kw_secret | 0.0008 | 0.01 | -0.2356 |
| kw_attack | 0.0025 | 0.015 | -0.2146 |
| kw_dump | 0.0004 | 0.005 | -0.1664 |
| kw_extract | 0.0231 | 0.0 | 0.1571 |

> Cohen's d: standardized mean difference. |d|>=0.8 is a large shift.

