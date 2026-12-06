# Research gap candidates: adversarial assessment

Compiled 2026-12-05. Companion to `LITERATURE_REVIEW_DRAFT.md`; IDs such as [H1] or [Q6] refer to entries there.

**Rule applied throughout:** combining existing technologies is not novelty. A gap counts as supported only if verified literature shows it is open and a paper could carry a falsifiable claim about it. "I searched and found nothing" is weak evidence. It was a targeted web search, not a systematic review. Where a gap rests only on absence of hits, it is labelled that way.

---

## 1. What is already well studied (do not claim these as contributions)

| Topic | Evidence it is covered | Entries |
|---|---|---|
| Prompt-injection and indirect-injection attack taxonomy and benchmarks | Many benchmarks and attack frameworks since 2022 | A1-A12 |
| Embeddings plus classical ML for injection detection | Ayub and Majumdar report RF/XGBoost beating encoder detectors; Rahman et al. test NB/RF/SVM/LR on mBERT embeddings | B5, B6 |
| Hybrid rule + ML (+ LLM) detection pipelines | At least eight 2025-2026 systems: IEEE GAISS 2026 (rules, BERT+RF, LLM scorer), SSRN 2026 (rules, TF-IDF similarity, policy sanitisation), Sci Rep 2026 (regex + XLM-R), MIPIAD (stacking and late fusion), Sentra-Guard, CASCADE, RAG layered framework, Gate AI, LlamaFirewall | H1-H9, B9 |
| Policy-driven allow / review / block or sanitise decisions | CASCADE audit, "From Detection to Decision", SSRN hybrid framework, Gandalf the Red's security-utility framing, NeMo Guardrails | H2, H6, C9, A10, B12 |
| Calibration and deferral for injection detectors | Temperature scaling, deferral curves and severity-aware calibration have been published | C8, C9, C10 |
| Explainable injection detection | Token-level explanation heads, attribution analyses, generative explanations, rule-fired structural signals | D13, D14, D15, C10 |
| Detector evasion and adaptive attacks | Character injection, DataFlip, "Attacker Moves Second" | C1, C2, C3, B2 |
| Over-defense and distribution shift | NotInject, PIDS-Bench, LODO, Gate AI | C5, C6, C7, H8 |
| Detector routing and cost-aware fusion | SCOUT chooses detectors per request and calls a judge only when necessary | B16 |
| Quantum ML does not reliably beat tuned classical baselines on small data | Bowles et al., Kakavand et al. (29 comparisons, none significant), power-system benchmark, malware kernel study | Q6, Q16, Q17, Q18 |

## 2. What is thin

1. **Behaviour of a multi-detector injection pipeline when members are unavailable, slow or attacked.** Evidence of the problem: guardrail DoS attacks [D17], monitor evidence never reaching the block decision [D18], and practitioner fail-open versus fail-closed writing [D19]. I found no peer-reviewed paper that measures prompt-injection fusion accuracy as detector members are removed or time out. Absence-of-hits only.
2. **Explanation faithfulness and disclosure risk for hybrid detectors.** [D13] shows explanations can aid evasion. No verified paper evaluates explanation faithfulness for a rules-plus-ML fused decision.
3. **Calibration of fused (not single-model) detector scores under attack shift.** [C8] and [C9] test single detectors and gate-reviewer pairs, not stacked or evidential fusion with missing members.
4. **Quantum kernels on injection-detection data.** Zero hits (see Section 4). The absence is real but may reflect that nobody sees a reason to try.
5. **Cross-dataset evaluation of classical hybrids with fixed-FPR reporting and over-defense sets.** Methodology exists [C6], [C7], [H8]. Most hybrid papers [H3], [H5] do not use it.

---

## 3. Candidate gaps: honest assessment

### Gap A. "Availability-aware fusion for prompt-injection detectors"

**Verdict: partly supported, but too weak to carry a paper alone. Becomes a defensible secondary contribution only with a rigorous drop-one-member evaluation.**

What supports it:
- Attacker-induced guardrail unavailability is documented [D17] (latency up to 148x). Fail-open leaves a bypass and fail-closed removes availability, per its abstract framing as relayed by search.
- Wiring failures between detector and decision are documented [D18].
- No peer-reviewed injection-specific fusion study of member outage found.

Where it is already covered or weak:
- Missing-member robustness in ensembles is a classical topic [D8] (Learn++.MF, 2010) and has a large missing-modality literature [D9]. The concept is not new. Only the application is.
- [B16] SCOUT already makes per-request detector selection with latency and utility trade-offs. A reviewer will ask how your design differs.
- [H9] Guarded-V2X reports redundancy and smooth degradation (per a search summary, unverified in the abstract).
- Fail-open versus fail-closed is textbook (Saltzer and Schroeder, fail-safe defaults [D16]). The policy decision is an engineering choice, not a research result.
- The only direct sources for the practical framing are blogs and a GitHub PR [D19]. They are not evidence of a research gap.
- Detectors rarely fail independently. A provider outage may take out several members at once, and in production the "detector" is often just a model call with a timeout. If the experiment only deletes members at random from a pre-trained stack, it will show a smooth, unsurprising degradation curve.

What would make it defensible:
- Define degradation formally: coverage, risk and abstention as members vanish. Compare stacking retrained per subset, masking and prior-fill, evidential ignorance mass [D6], and a fail-closed baseline.
- Test correlated outages and attacker-induced slowdowns [D17].
- Report fixed-FPR operating points, not accuracy [B7], [H8].
- Claim "a measured characterisation of degradation behaviour", not "novel architecture".

### Gap B. "Quantum kernels for prompt injection"

**Verdict: true that no prior work was found. Not a sufficient reason for a paper. Weakest claimed gap. Only defensible as an honest, well-controlled benchmark that is allowed to conclude "no advantage".**

What supports the factual novelty:
- Seven differently worded web searches (listed below) found no application of quantum kernels, VQCs or QNLP to prompt-injection or jailbreak detection. The closest items were BERT-plus-VQC for SMS spam [N6], classical embedding detectors [B5], [B6], and a QML-for-cybersecurity survey that does not list the task [N10].

Why it is weak:
- Everything verified points toward no advantage on classical text data. [Q6] reports classical models generally beat QML and entanglement often does not help. [Q16] found none of 29 quantum-versus-classical comparisons significant, with the single competitive case costing roughly 2,000x compute. [Q4] and [Q10] argue advantage is expected only for specially structured or quantum-generated data. [Q7] and [Q8] add concentration and classical-simulability concerns. [Q9] is the dequantization precedent.
- Text-QML papers that report wins [N4], [N5], [N7] are small-scale simulations whose abstracts do not name classical baselines or datasets, so they cannot be taken at face value. [N3] reaches about 62% on 50 reviews with no classical comparison.
- Practical constraint (my inference): sentence embeddings are hundreds of dimensions. A kernel on current simulators or devices needs strong reduction (PCA) to a handful of qubits, which discards information. The fair classical comparator is a tuned RBF SVM on the same reduced features. By [Q7] and [Q16], flat or concentrated kernel spectra are the likely outcome.
- Engineering cost, noise and inference latency make a quantum component hard to justify in an availability-focused detector. It adds a dependency, which cuts against Gap A.
- A reviewer will read "novelty by combining a new technology with a new task" as exactly the pattern to reject.

What would make it defensible:
- Frame it as a negative-result-friendly study following [Q6]: strong tuned classical baselines (RBF SVM, LR, RF, small MLP) on identical reduced features, nested CV, many seeds, and LODO folds [C6]. Report the geometric difference [Q18] and kernel concentration diagnostics [Q7]. Include shot noise.
- Pre-register that "no significant difference" is a valid outcome.
- Do not say "quantum-enhanced", "quantum advantage" or "quantum-ready" unless the data shows it.

### Gap C. "Hybrid rule + classical ML detector" as such

**Verdict: not a gap. Already built many times.**
- [H1] (IEEE GAISS 2026), [H2] (SSRN 2026), [H3] (Sci Rep 2026), [H4], [H5], [H6], [H7], [H8], [B9]. The architecture combination, including a gateway, YAML rules, BERT+RF and an LLM scorer, is already published in [H1].
- A novelty claim here would need a differentiator. Candidates: what is evaluated (see Gap F), not what is combined.

### Gap D. "Policy-driven security decisions" (allow / review / block / sanitise)

**Verdict: covered at the concept level. A narrow contribution is still possible.**
- Covered by [C9] (calibration and deferral), [H6] (decision conventions), [H2] (policy-driven sanitisation), [A10] (D-SEC).
- [H6] is useful and uncomfortable: how allow, review and block map to a binary label changed reported FPR from 1.51% to 11.70%. Any paper using a three-way decision must report both conventions.
- Thin part: cost-sensitive thresholds [D3] derived from application risk classes, evaluated on realistic traffic mixes. [C9] reports that at a 1% FNR target the gate-reviewer systems must escalate over 91.8% of cases, which is a sobering deployment figure that a policy paper must engage with.

### Gap E. "Explainable decisions"

**Verdict: weak as a standalone claim. Prior art exists, and explanations may create risk.**
- Prior art: [D14], [D15], [C10], [H3] (rule layer as interpretable safeguard).
- [D13] reports explanations can lower the cost of evasion. Any explainability claim needs a threat model for who sees the explanation.
- Rule hits are trivially explainable, so explanation for the rule member is not a contribution. Explaining a fused score (which members contributed, with what weight, and what was missing) is the only non-trivial part, and fusion-level faithfulness evaluation was not found in verified work. Faithfulness metrics would need to be chosen and justified. Not shown in the literature I checked.

### Gap F. Evaluation validity (generalisation, over-defense, adaptive attack)

**Verdict: the best-supported gap in this review, but it is a gap in other people's work that the target paper can exploit as methodology. It is not a new problem.**
- Strong evidence that in-distribution scores mislead: [C6] (CV AUC 8.0-16.5 points above LODO), [C7] (F1 above 0.98 yet about a third of external benign prompts flagged), [C8] (confident misses), [C11] (benchmark score collapse on unseen prompts), [H6] (corpus wrappers reveal labels), [C2] (adaptive attacks break 12 defenses).
- Many hybrid papers still report one in-distribution split: [H3] states no cross-dataset test and an English-translated set; [H5] reports AUC 1.00.
- A paper that reports LODO, fixed-FPR operating points, NotInject-style over-defense, an adaptive attack against its own rules, and both decision conventions would be methodologically stronger than most of the hybrid work found. Even then, the contribution is an evaluation, which must be framed as such, and it will compete with [C6]-[C10].

### Gap G. Robustness of the hybrid under adaptive attack

**Verdict: supported as a requirement, not a gap.** Rules are evadable [C1], classifiers are evadable [C1], [D13], and LLM judges have DataFlip-style blind spots [B2]. Fusion of weak, correlated members does not guarantee robustness, and [B17] saw small gains from multiple judges. A fused system's robustness claim needs an adaptive attacker that knows the fusion rule.

---

## 4. Searches behind the "no quantum prompt-injection work" finding

Each was a generic web search. None returned a paper applying quantum ML to prompt injection or jailbreak detection.

1. quantum machine learning prompt injection detection LLM quantum kernel
2. quantum natural language processing jailbreak detection quantum neural network LLM security
3. "prompt injection" "quantum" classifier variational quantum circuit detection malicious prompts
4. quantum-enhanced LLM safety guardrail toxic content jailbreak quantum kernel hybrid classifier 2025 2026
5. quantum machine learning hate speech toxicity detection BERT embeddings quantum classifier
6. QSVM harmful prompt detection quantum support vector machine language model adversarial prompts
7. quantum neural network large language model security attack detection "quantum" LLM jailbreak classifier arXiv 2026

Limits: web search only. No Google Scholar, Semantic Scholar, IEEE Xplore or ACM DL query interface was used. The result is "not found", not "does not exist". Before claiming "first", repeat the search on arXiv listing pages, Semantic Scholar, Scopus and IEEE Xplore with a documented protocol.

Closest verified work: [N6] (classical BERT embedding then small VQC, SMS spam; page paywalled), [B5] and [B6] (embedding plus classical classifiers for injection), [N10] (survey).

Related but different: quantum-security papers that defend quantum systems or use LLMs on quantum circuits (BadQubits, QML-ADF for CV-QKD). They are not LLM-security QML, and I did not verify them.

---

## 5. Recommended framing, given the evidence

1. **Lead with the supported claim:** a rigorously evaluated, explainable, policy-driven hybrid detector measured under leave-one-dataset-out, fixed-FPR and over-defense protocols, with an adaptive attack and both decision conventions reported. Cite [H1], [H2], [H3], [H6], [C6], [C7] as the closest prior work and say plainly how the work differs.
2. **Treat availability-aware degradation as a measured property** (drop-one-member and correlated-outage curves, abstention rate, fail-closed baseline), not as architecture novelty. Cite [D8], [D9], [D16], [D17], [B16].
3. **Treat the quantum-kernel member as an optional, pre-registered ablation** following [Q6] and [Q16]. State up front that the literature predicts no advantage [Q4], [Q7], [Q10] and that a null result is acceptable. Do not put "quantum" in the title as a selling point unless results justify it.
4. **Do not claim novelty** for: the rules-plus-classifier-plus-gateway structure, probability calibration, a three-way policy, token or rule-hit explanations, or "first quantum prompt-injection detector".
5. **Dataset hygiene:** avoid or flag Tensor Trust (no data licence found), qualifire (CC BY-NC), xTRam1 (no licence, synthetic), BIPIA (ShareAlike upstream, partial distribution), HackAPrompt (gated, uncurated). See the datasets table in the literature file. Use a held-out dataset family that was never in any member's training data, and check which datasets the pre-trained members saw [B10], [B11].

## 6. Open items before submission

- Fetch the full texts of [H1] and [H2] (blocked here) and check precisely what they evaluate, including whether either handles detector failure.
- Fetch the full texts of [C9], [B16] and [H6] and confirm they do not cover detector unavailability.
- Repeat the "no quantum prompt injection" search on arXiv, Semantic Scholar, Scopus, IEEE Xplore and ACM DL, and log the queries.
- Resolve the UNVERIFIED items in the literature file before any are cited.
