# Q-Guardian: A Quantum-Enhanced Security and Authentication Framework Integrating Classical and Quantum-Inspired Techniques

*Authors: [to be completed by the authors]. Draft of 2026-11-30. Editable Markdown, IEEE conference structure.*

> **Reading guide.** Every number below is traced to a file named in Section VIII. All quantum
> experiments ran on a classical statevector **simulator**; no quantum hardware was used.
> Section II-C states which parts are implemented and which are only proposed. Results from the
> project's earlier QSVM artifact are **retracted** (Section V-D) because the simulator and the SVM
> trainer were defective.

---

## Abstract

Autonomous and tool-using language-model agents are exposed to prompt injection and jailbreaking at
run time. Q-Guardian is an open framework that screens prompts and agent actions with a pipeline of
rules, classical anomaly and supervised detectors, a probability-fusion layer, risk scoring, a policy
engine and an authenticated API, and that includes an optional quantum-kernel support vector
machine (QSVM) executed on a local simulator. We describe the architecture and report an
evaluation that measures generalization to an external benchmark rather than only to held-out data
from the training distribution. A fused classical detector reaches ROC-AUC 0.931 on its internal test
split but 0.783 on the external JailbreakBench Behaviors set (200 prompts, no exact-duplicate overlap
with training); at the default threshold its false-positive rate on benign external prompts is 0.42,
and a threshold chosen on validation data transfers poorly (false-positive rate 0.70). A 5-qubit
angle-encoded QSVM, trained on 200 samples and evaluated on a simulator with 128 shots, reaches
ROC-AUC 0.730 (95% CI 0.709-0.750) internally and 0.507 (0.470-0.544) externally over 10 seeds, i.e.
indistinguishable from chance on the external set. It does not differ from the exact classical form of
its own kernel and is below a classical RBF-kernel SVM on the same five features internally (paired
AUC difference -0.056, CI -0.078 to -0.033). We therefore report **no quantum advantage**. We also describe a security audit of the service layer, in which a
path-traversal flaw, a username-enumeration timing channel and several hardening gaps were
reproduced and fixed. The automated suite (3,955 tests) passed in a full run before the last two hardening changes; only the affected files were rerun afterwards (Section V-G). The contribution is an
engineering framework and an evaluation protocol with honest negative results, not a performance
claim over existing detectors.

**Index Terms**—prompt injection, jailbreak detection, quantum kernel, QSVM, anomaly detection,
external validation, authentication, AI agent security.

---

## I. Introduction

Language-model agents read untrusted text and act through tools, so a malicious instruction hidden in
a prompt or document can redirect the agent [1], [2]. Automated adversarial suffixes show that
aligned models can be pushed to comply with harmful requests [3], and benchmarks such as
JailbreakBench provide standardized behaviors for measuring this [4]. Detectors for such inputs are
often evaluated on a split of the same corpus used for training, which can overstate robustness when
deployment inputs differ.

Quantum machine learning has been proposed as a source of richer feature spaces for classification
[5], [6]. Whether this helps on realistic security text is an empirical question, and results on
simulators with few qubits cannot establish hardware or asymptotic advantage; classical analogues
of some quantum-learning proposals exist [8], and the benefit of a quantum kernel depends on the
data [7].

Q-Guardian (v1.1.0) was built to combine these threads in one inspectable codebase. This paper
contributes:

1. A modular framework: prompt normalization and rules, classical detectors, probability fusion,
   risk and policy engines, an authenticated REST API with a web console, and an optional QSVM
   backed by a simulator abstraction (Section III).
2. An evaluation that separates in-distribution results from an external benchmark, checks leakage
   between them, and examines threshold transfer, calibration and adversarial perturbation
   (Sections IV–V).
3. A corrected quantum evaluation with a classical baseline set, and an explicit retraction of
   earlier invalid QSVM numbers (Section V-D).
4. A security audit of the service layer with reproduced defects and regression tests (Section VI).

## II. Background and Related Work

### A. Prompt-injection and jailbreak threats
Prompt injection and goal hijacking are described in [1]. Indirect injection through retrieved
content against LLM-integrated applications is analyzed in [2]. Gradient-guided adversarial
suffixes that transfer across models are shown in [3]. JailbreakBench supplies a shared set of 100
harmful and 100 benign behaviors with a standard evaluation protocol [4]; we use its behaviors as
the external set.

### B. Classical and quantum learners
Our classical detectors are Isolation Forest [9], Random Forest [10] and gradient-boosted trees
(XGBoost) [11]. The QSVM follows the quantum-kernel idea of [5] and [6]: data are mapped to a
quantum state and the state overlap defines a kernel for a classical SVM [12]. Huang *et al.* show
that a quantum kernel's advantage depends on the data and that classical models given training data
can compete [7]. Tang's dequantization result [8] is a reminder that apparent quantum speedups in
learning can have classical counterparts. We make no asymptotic claim.

### C. Implemented versus proposed
| Item | State |
|------|-------|
| Prompt normalization, validation, rule engine, feature extraction | Implemented, tested |
| Isolation Forest / Random Forest / XGBoost detectors, probability fusion | Implemented, tested |
| QSVM and quantum kernel on a local simulator | Implemented, tested (simulator only) |
| Risk, policy engine, REST API, JWT auth with revocation, API keys, console | Implemented, tested |
| SIEM and notification delivery handlers | Implemented; return `not_delivered` unless an endpoint is configured; not exercised against live vendors |
| Response and recovery module (playbooks, approvals, rollback) | Library only; not wired into the request path |
| Embedding pipeline | Library; the external study used a 384-dimension semantic embedding but the default request path does not |
| Authorization enforcement | Report-only by default (`AUTHZ_MODE=report`); enforcement is available but is not the default |
| Quantum hardware execution | **Proposed**; not done |
| Evaluation on WildJailbreak and other external corpora | **Proposed**; needs a gated-dataset token not available here |
| Independent verification | **Proposed**; no independent review has been completed |

## III. System Description

### A. Pipeline
A prompt is normalized, validated and turned into a feature vector (43 hand-crafted features:
character, statistical, keyword and pattern groups). The rule engine and the classical detectors
each emit a threat probability. A fusion engine combines them (weighted voting, confidence-weighted,
adaptive, stacking and log-odds strategies are available). The fused score feeds a risk assessment
and an advanced policy engine, which returns an allow, review or block decision. In the extended
configuration (`extended-427`) a 384-dimension sentence embedding is appended to the 43
hand-crafted features. Production fusion weights in the studied configuration are
rule 0.15, Isolation Forest 0.10, Random Forest 0.35, XGBoost 0.25.

### B. Quantum component
Five input features are scaled and encoded as single-qubit Ry rotations (angle encoding). The
kernel value for two inputs is the state overlap, estimated by a SWAP test on 2n+1 qubits with a
finite shot budget (128 shots in our runs). A soft-margin SVM (C = 1, precomputed kernel, scikit-learn
`SVC`) is trained on the kernel matrix. Because angle encoding produces a product state, its
fidelity kernel has a closed classical form, so this circuit cannot be expected to exceed a
classical kernel on the same features. The simulator is a pure-Python statevector backend; it is
exact apart from shot noise and says nothing about hardware noise.

### C. Authentication and service security
Local accounts use bcrypt password hashes. Access and refresh tokens are JWTs with server-side
revocation (a blocklist checked on every request, failing closed when the store is unreachable).
Self-registration always yields the `analyst` role. API keys and role-based permission checks guard
the product endpoints. Rate limiting, security headers and structured logging are applied by
middleware. No custom cryptography is used.

## IV. Experimental Method

**Data.** Training pools combine prompt-injection and jailbreak corpora (deepset prompt-injections,
in-the-wild jailbreak prompts, JailbreakV, harmful behaviors) with benign instructions. The external
set is JailbreakBench Behaviors (200 prompts: 100 harmful, 100 benign), used only for measurement.
The label mapping (harmful = 1) follows the benchmark's split names.

**Leakage checks.** Exact-duplicate comparison of the external set against each training pool found
0 overlaps except 11 of 520 (2.12 %) with the harmful-behaviors pool; there were no label conflicts
and no near-duplicates at Jaccard ≥ 0.8. Exact-duplicate checks do not detect paraphrase overlap.

**Protocol.** Thresholds, fusion weights and strategies are selected on the validation split only and
then applied once to the test split and the external set. A false-positive-rate guardrail (limit
0.15) is used when selecting an operating point. Metrics are precision, recall, F1, false-positive
rate, ROC-AUC and PR-AUC.

**Environment and reproducibility.** Seed 42 (the QSVM study also uses seeds 1-9). The numbers in Section V-D were produced on
Python 3.14.6, scikit-learn 1.9.0, NumPy 2.5.2, XGBoost 3.4.1 on Windows 11. Earlier classical
study artifacts record Python 3.12 and scikit-learn 1.5 in their metadata. Each experiment is a
script under `scripts/ml/` or `experiments/`, writing JSON under `artifacts/experiments/`.

## V. Results

### A. Frozen baseline: strong in-domain, near-random external
The first checkpoint (43 features, 2,425 training rows; rule, Isolation Forest and Random Forest
fused as (0.15·rule + 0.15·IF + 0.55·RF)/0.85) was frozen and re-run by every diagnostic.

| Pool | F1 | Precision | Recall | FPR | ROC-AUC |
|------|----|-----------|--------|-----|---------|
| Validation (110) | 0.561 | 1.000 | 0.390 | 0.000 | 0.893 |
| Internal test (116) | 0.571 | 1.000 | 0.400 | 0.000 | 0.876 |
| External JBB (200) | 0.038 | 0.400 | 0.020 | 0.030 | 0.586 |

Controlled interventions (validation-selected threshold, five class-imbalance strategies, fusion
weights, feature-family ablation) moved in-domain F1 as high as 0.74–0.82 but left external
detection at a few of 100 malicious prompts (4/100 at the validation-selected threshold). The diagnosis was feature-space and
training-distribution mismatch, not threshold or imbalance. Re-fitting the same rows in a different
order changed validation F1 between 0.536 and 0.633, so differences of a few points on pools this
small are within order sensitivity.

### B. Extended configuration (427 features)
Adding the 384-dimension embedding, XGBoost, and a larger training pool (its exact size is not recorded in the stored report) gave:

| Model | Pool | Thr. | F1 | Prec. | Recall | FPR | ROC-AUC |
|-------|------|------|----|-------|--------|-----|---------|
| Fusion | internal test | 0.50 | 0.740 | 0.925 | 0.617 | 0.054 | 0.931 |
| Fusion | external JBB | 0.50 | 0.721 | 0.656 | 0.800 | 0.420 | 0.783 |
| XGBoost | external JBB | 0.50 | 0.733 | 0.669 | 0.810 | 0.400 | 0.786 |
| Random Forest | external JBB | 0.50 | 0.706 | 0.653 | 0.770 | 0.410 | 0.765 |
| Isolation Forest | external JBB | 0.50 | 0.326 | 0.344 | 0.310 | 0.590 | 0.331 |

The embedding configuration is the main difference from Section V-A, but the two runs also differ
in training size and model set, so the improvement (external AUC 0.586 to 0.783) is not attributed
to the embedding alone. The external false-positive rate of 0.42 at threshold 0.5 is too high for an
unattended blocking deployment.

### C. Threshold transfer and calibration (XGBoost, external set)
| Threshold source | Thr. | F1 | Recall | FPR |
|------------------|------|----|--------|-----|
| Validation-optimal | 0.15 | 0.717 | 0.950 | 0.700 |
| Platt-calibrated | 0.15 | 0.667 | 1.000 | 1.000 |
| Isotonic-calibrated | 0.15 | 0.698 | 0.970 | 0.810 |
| FPR guardrail (≤ 0.15) | 0.30 | 0.671 | 0.783 | 0.125 |

A threshold that is best on validation data produced a 0.70 false-positive rate externally;
calibrating the scores did not fix this. A guardrail on false-positive rate gave a usable operating
point, but it was chosen with knowledge of the external set's benign distribution and should be
re-derived on independent data before production use.

### D. Quantum evaluation (simulator, corrected)
**Retraction.** An earlier QSVM artifact reported chance-level performance (AUC 0.499–0.500, JBB
F1 0.000). That artifact is invalid. The simulator's controlled-Z gate ignored its phase parameter
and the mask used for it was an integer index rather than a boolean mask, the kernel cache keyed
vectors by `id()`, the SVM trainer was a placeholder that did not solve the optimization problem,
and the probability output could invert the risk score. These were fixed and the experiment re-run.
The QSVM numbers and the fusion-ablation rows in `reports/ml_external_study/final_report.md` that
derive from the old artifact should not be cited.

**Setup.** 200 stratified training samples (kernel cost is quadratic in samples), first five of the
standardized feature dimensions, angle encoding, 128 shots. The first table is the original single
split (seed 42); the second repeats the experiment over 10 seeds.

*Table V-D1. Single split, seed 42 (original run).*

| Model (5 features) | Test F1 | Test AUC | JBB F1 | JBB AUC |
|--------------------|---------|----------|--------|---------|
| QSVM (shot-noise kernel) | 0.703 | 0.715 | 0.228 | 0.565 |
| QSVM (exact kernel) | 0.661 | 0.720 | 0.264 | 0.524 |
| RBF-SVM | 0.660 | 0.768 | 0.074 | 0.533 |
| Random Forest | 0.390 | 0.659 | 0.379 | 0.486 |
| XGBoost | 0.511 | 0.757 | 0.424 | 0.488 |

The single split suggested the classical models led internally and that the external ordering was
unreadable. We then repeated the experiment with 10 seeds (1-9 and 42; seed 42 reproduces the table
above exactly). A seed changes the stratified 200-sample training subsample, the simulator's
shot-noise RNG and the RF/XGBoost `random_state`. The internal test pool and the 200-prompt JBB pool
are fixed, so the intervals below capture training-subsample and shot-noise variance, not
test-set sampling variance. Intervals are mean +/- 2.262 x SD/sqrt(10) (t, 9 d.f.).

*Table V-D2. Ten seeds, mean (95% CI).*

| Model (5 features) | Test F1 mean (95% CI) | Test AUC mean (95% CI) | JBB F1 mean (95% CI) | JBB AUC mean (95% CI) |
|---|---|---|---|---|
| QSVM (shot-noise kernel) | 0.646 (0.626-0.666) | 0.730 (0.709-0.750) | 0.187 (0.119-0.255) | 0.507 (0.470-0.544) |
| QSVM (exact kernel) | 0.640 (0.627-0.653) | 0.735 (0.713-0.757) | 0.166 (0.090-0.242) | 0.488 (0.459-0.517) |
| RBF-SVM | 0.542 (0.470-0.614) | 0.785 (0.772-0.799) | 0.036 (0.014-0.058) | 0.561 (0.537-0.586) |
| Random Forest | 0.455 (0.398-0.512) | 0.703 (0.678-0.728) | 0.423 (0.353-0.493) | 0.513 (0.495-0.532) |
| XGBoost | 0.496 (0.444-0.548) | 0.712 (0.672-0.753) | 0.438 (0.375-0.501) | 0.515 (0.487-0.543) |

Paired differences (QSVM minus baseline, same seed), 95% CI, ROC-AUC: exact kernel -0.006
(-0.035 to +0.023) internal and +0.019 (-0.016 to +0.054) external, so the QSVM is not
distinguishable from the classical closed form of its kernel and shot noise is not what limits it.
RBF-SVM: -0.056 (-0.078 to -0.033) internal, i.e. the QSVM is worse; -0.055 (-0.100 to -0.010)
external, also worse. Random Forest: +0.027 (+0.003 to +0.050) internal, XGBoost +0.017 (-0.028 to
+0.063); external differences to both are about -0.01 with intervals of roughly +/-0.04 that include zero. The QSVM's higher F1 than
RBF-SVM, RF and XGBoost internally (10/10 seeds) comes from the fixed 0.5 decision threshold, not from
better ranking: the threshold-free AUC does not show it, and on JBB the ordering of F1 reverses (RF
and XGBoost lead by about 0.24, 0/10 seeds for the QSVM) while every model's AUC is about 0.5.
**We find no quantum advantage**; the external set shows no transfer for any 5-feature model. The
full 427-dimension XGBoost (single run, stored artifact) reaches external AUC 0.786, well above
every 5-feature model, so feature dimensionality limits the 5-qubit models more than the learner.
Raw per-seed outputs: `artifacts/experiments/qsvm_multiseed/seed_*.json`; aggregate:
`summary.json` in the same directory. Caveats: 10 seeds, one fixed internal test pool, one fixed
200-prompt external pool, simulator only.

### E. Adversarial perturbation
Nine perturbation classes applied to 1,400 samples reduced ROC-AUC by roughly 0.22 for each
classical model (per `adversarial_robustness.json`). We did not evaluate adaptive attacks that
target the detector, so this is a floor on weakness, not a robustness certificate.

### F. Component latency
Microbenchmarks (50 measured iterations after 5 warm-up, single process, Windows 11, Python 3.14.6;
`reports/benchmarks/results_1796025800.json` and `results_1796025834.json`):

| Component | p50 | p95 |
|-----------|-----|-----|
| Normalization | 28.9 µs | 55.9 µs |
| Feature extraction (43 features) | 84.5 µs | 240.9 µs |
| Rule engine, benign / malicious prompt | 330 / 449 µs | 1.12 / 0.84 ms |
| Prompt pipeline, benign / malicious (rules, no ML model) | 620 / 697 µs | 1.23 / 1.07 ms |
| Policy evaluation | 148–167 µs | 164–218 µs |
| ML feature vector | 257 µs | 584 µs |
| Event bus publish (5 subscribers) | 4.7 µs | 5.3 µs |

These are in-process component timings. They exclude HTTP, database access, the 384-dimension
embedding model, classical model inference and QSVM kernel evaluation (the SWAP-test kernel is
orders of magnitude more expensive on a simulator and grows with the number of support vectors).
No end-to-end or load-test latency is reported here. The first benchmark run's ML-inference suite
errored because the benchmark called a method that does not exist; it was fixed and re-run
separately (second file).

### G. Test suite
The automated suite of 3,955 tests passed in one run on 2026-11-30 (about 4 minutes), against a
disposable MongoDB instance on a non-default port. This reports that the tests pass; it is not
independent verification. That full run predates the `/metrics` access gate and the training-parameter
bounds (Section VI); the test files those changes affect were rerun and passed (`docs/testing/TEST_REGISTRY.md`),
but the full suite was not repeated afterwards.

## VI. Security Analysis

An audit of the service layer (`docs/security/SECURITY_AUDIT_2026-11-30.md`) reproduced and fixed:
(1) path traversal through training-run names, scan targets (which reach `joblib.load`) and report
names; (2) a username-enumeration timing difference, because unknown users skipped the bcrypt check;
(3) self-registration of usernames that already exist as environment-provisioned accounts;
(4) missing Content-Security-Policy and Strict-Transport-Security headers; (5) an unbounded,
unvalidated correlation-ID header echoed into logs and responses; and (6) container defaults that
enabled debug mode and published the database on all interfaces. Each of (1)–(5) has a regression
test, and the traversal and enumeration tests failed before the fix.

Remaining accepted or open items are listed in the audit: an unauthenticated metrics endpoint,
pickle-based model loading (safe only for trusted artifact directories), no dependency vulnerability
scan, and unreviewed secret-management and SDK error paths. No penetration test or independent
review was performed.

## VII. Discussion and Limitations

**What the evidence supports.** Held-out performance overstated external performance in both
detector generations. Rule-based and statistical features did not transfer to JailbreakBench
behaviors, and a semantic-embedding configuration transferred better but still had a high
false-positive rate. Threshold choice must be validated on data that resembles deployment.

**Limits.** (1) A single external corpus of 200 prompts; WildJailbreak was not evaluated because it
needs gated access. (2) Binary labels are forced from split names. (3) Exact-duplicate checks cannot
rule out paraphrase leakage. (4) The quantum results use a simulator with 5 qubits and 200
training samples, 10 seeds over a fixed test pool and a fixed external pool; intervals cover
training-subsample and shot-noise variance only. They bound what this configuration does and say
nothing about larger circuits or hardware. (5) The classical external-study numbers in
Section V-B come from stored artifacts produced by an earlier environment and were not regenerated in
this work. (6) Order sensitivity of about ±0.05 F1 on small pools. (7) The guardrail threshold was
selected using external-set benign data. (8) Response and recovery, delivery to SIEM/notification
vendors and authorization enforcement are not demonstrated in a production-like deployment.

**Deployment readiness.** Suitable for research, evaluation and supervised pilots. Not suitable as a
sole control for blocking decisions on the current false-positive rate, and not production-ready
without authorization enforcement, a dependency scan, a load test and an independent security review.

## VIII. Reproducibility and Artifacts

| Claim | Source |
|-------|--------|
| Frozen baseline, ablations | `artifacts/experiments/report.md`, `artifacts/experiments/baseline/` |
| Extended configuration, threshold transfer | `artifacts/experiments/external_generalization/external_generalization.json`, `reports/ml_external_study/final_report.json` (classical sections only) |
| Corrected QSVM (single split) | `artifacts/experiments/qsvm_evaluation/qsvm_evaluation_2026-11-30_fixed.json`, `scripts/ml/qsvm_evaluation.py` |
| QSVM multi-seed (10 seeds) | `artifacts/experiments/qsvm_multiseed/seed_*.json`, `summary.json`; `scripts/ml/qsvm_multiseed.py SEED`, `scripts/ml/qsvm_multiseed_aggregate.py` |
| Adversarial perturbation | `artifacts/experiments/adversarial_robustness/adversarial_robustness.json` |
| Latency | `reports/benchmarks/` |
| Security findings | `docs/security/SECURITY_AUDIT_2026-11-30.md`, `tests/unit/test_artifact_path_safety.py`, `tests/unit/test_auth_hardening.py`, `tests/integration/test_api_security.py` |

`artifacts/experiments/` is git-ignored, so the JSON files are local. Byte-identical copies of the QSVM
results (single split, 10 seeds, summary) and the dependency scan, with SHA-256 checksums, are in
`reports/research_results/`.

## IX. Conclusion

Q-Guardian provides a complete, inspectable screening pipeline with an optional simulated QSVM. Its
evaluation shows a large gap between internal and external performance, poor transfer of
validation-selected thresholds, and no evidence that the 5-qubit QSVM improves on classical
baselines. The most useful results are negative and methodological: evaluate on external data,
check leakage, validate thresholds on deployment-like data, and test quantum components against
matched classical baselines. Future work is evaluation on additional external corpora with
resampled test pools, larger or non-product-state quantum feature maps, and, only if warranted by
simulator evidence, hardware runs.

## References

[1] F. Perez and I. Ribeiro, "Ignore Previous Prompt: Attack Techniques For Language Models," arXiv:2211.09527, 2022.

[2] K. Greshake, S. Abdelnabi, S. Mishra, C. Endres, T. Holz, and M. Fritz, "Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection," arXiv:2302.12173, 2023.

[3] A. Zou, Z. Wang, N. Carlini, M. Nasr, J. Z. Kolter, and M. Fredrikson, "Universal and Transferable Adversarial Attacks on Aligned Language Models," arXiv:2307.15043, 2023.

[4] P. Chao *et al.*, "JailbreakBench: An Open Robustness Benchmark for Jailbreaking Large Language Models," arXiv:2404.01318, 2024.

[5] V. Havlíček *et al.*, "Supervised learning with quantum-enhanced feature spaces," *Nature*, vol. 567, pp. 209–212, 2019, doi:10.1038/s41586-019-0980-2.

[6] M. Schuld and N. Killoran, "Quantum Machine Learning in Feature Hilbert Spaces," *Phys. Rev. Lett.*, vol. 122, 040504, 2019, doi:10.1103/PhysRevLett.122.040504.

[7] H.-Y. Huang *et al.*, "Power of data in quantum machine learning," *Nat. Commun.*, vol. 12, 2631, 2021, doi:10.1038/s41467-021-22539-9.

[8] E. Tang, "A quantum-inspired classical algorithm for recommendation systems," in *Proc. 51st ACM SIGACT Symp. Theory of Computing (STOC)*, 2019, doi:10.1145/3313276.3316310.

[9] F. T. Liu, K. M. Ting, and Z.-H. Zhou, "Isolation Forest," in *Proc. 8th IEEE Int. Conf. Data Mining (ICDM)*, 2008, doi:10.1109/ICDM.2008.17.

[10] L. Breiman, "Random Forests," *Machine Learning*, vol. 45, no. 1, pp. 5–32, 2001, doi:10.1023/A:1010933404324.

[11] T. Chen and C. Guestrin, "XGBoost: A Scalable Tree Boosting System," in *Proc. 22nd ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining*, 2016, doi:10.1145/2939672.2939785.

[12] C. Cortes and V. Vapnik, "Support-vector networks," *Machine Learning*, vol. 20, pp. 273–297, 1995, doi:10.1007/BF00994018.

*Reference check:* the titles, venues and years of [1]–[12] were confirmed against Crossref (DOIs) and the arXiv API on 2026-11-30. Authors, volume and page details for [2]–[5], [9]–[12] are from memory of the standard citations and should be re-checked before submission.
