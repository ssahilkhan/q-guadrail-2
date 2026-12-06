# Three Verdicts

Snapshot `2f5ae89`, run `qexp_20261204_111357`, local simulator only.

## 1. Predictive advantage — NO

- QSVM alone (balanced, 5-fold): AUC 0.593 ± 0.046, MCC 0.261 ± 0.047,
  recall 0.163 at threshold 0.5.
- Fusion with vs without QSVM (5-fold): balanced accuracy 0.8778 vs 0.8833,
  AUC 0.9329 vs 0.9332, MCC 0.7663 vs 0.7729. Within noise, slightly negative.
- Three seeds confirm: 0.8840 vs 0.8870 balanced accuracy; 0.9342 vs 0.9359 AUC.
- The E1 balanced-accuracy "gain" (0.687 vs 0.624) is a threshold artifact on
  the 30/270 imbalance; AUC there falls from 0.921 to 0.867.

## 2. Computational advantage — NO

- No hardware; all execution is CPU statevector simulation.
- 5-qubit inference 76–108 ms/prompt; 6-qubit 113 ms/prompt.
- Training: 0.36 s (cap 20) → 1.41 s (40) → 5.50 s (80); AUC 0.635 → 0.632 →
  0.669.
- `2n+1` SWAP-test qubits → `2^(2n+1)` amplitudes; cost grows with n and shots.
- Kernel matrices are indefinite (8–38 negative eigenvalues), ridge-clipped at
  1e-10.

## 3. Overall quantum advantage — NO

Neither predictive nor computational benefit was observed. The provider is
valid and correctly integrated; the negative result is about value, not
plumbing. A materially different configuration (more informative encoding,
hardware-relevant kernel, paired significance test) is required before any
positive claim.
