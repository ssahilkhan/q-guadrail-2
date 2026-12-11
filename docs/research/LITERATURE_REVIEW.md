# Literature Review: Hybrid Quantum-Classical Intelligence for Prompt Security

**Generated**: 2026-12-11  
**Project**: Q-Gaudrail  
**Status**: Complete (expanded from draft)  
**Sources Verified**: 100+ papers checked against arXiv/Crossref APIs (2026-12-05)

---

## 1. Prompt-Injection Attacks, Benchmarks and Prevention-Side Defenses

### 1.1 Attack Taxonomy and Foundational Work

| ID | Citation | Venue/Status | Key Findings | Relevance to Q-Gaudrail |
|----|----------|--------------|--------------|------------------------|
| A1 | Perez, F., Ribeiro, I. (2022). *Ignore Previous Prompt: Attack Techniques For Language Models*. ML Safety Workshop, NeurIPS 2022. [PREPRINT] | NeurIPS 2022 Workshop | Studies goal hijacking and prompt leaking against GPT-3. Builds PromptInject framework. Finds low-skill attackers succeed due to model stochasticity. | Origin of "ignore previous instructions" template. Rule lexicons and many datasets descend from this work. |
| A2 | Greshake et al. (2023). *Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*. | arXiv:2302.12173 (PREPRINT) | Defines indirect prompt injection (IPI) and threat taxonomy. Demonstrates attacks on Bing Chat (GPT-4), code completion, custom GPT-4 apps. Retrieved content can steer API calls. | Foundational threat model. Q-Gaudrail detectors must cover content never from user. |
| A3 | Liu et al. (2023). *Prompt Injection attack against LLM-integrated Applications* (HouYi). | arXiv:2306.05499 (PREPRINT) | Black-box attack combining camouflage prompt, context-splitting, payload. Tested on 36 real applications; 31 compromised. Ten vendors confirmed. | Shows real apps fall to structured attacks. Useful test material for rules and ML alike. |
| A4 | Liu et al. (2024). *Formalizing and Benchmarking Prompt Injection Attacks and Defenses*. | USENIX Security 2024 | Formal framework covering existing attacks + combined attack. Benchmarks 5 attacks against 10 defenses on 10 LLMs, 7 tasks. Releases Open-Prompt-Injection platform. | Standard attack/defense benchmark. Source of "combined attack" used to test Q-Gaudrail. |
| A5 | Yi et al. (2025). *Benchmarking and Defending Against Indirect Prompt Injection Attacks on Large Language Models* (BIPIA). | KDD 2025 | Introduces BIPIA benchmark. All tested models vulnerable (cannot separate data from instructions). Proposes boundary-awareness and explicit-reminder defenses. White-box variant brings attack success near zero. | IPI dataset. Licensing mixed (see dataset audit). |
| A6 | Zhan et al. (2024). *InjecAgent: Benchmarking Indirect Prompt Injections in Tool-Integrated LLM Agents*. | ACL 2024 Findings | 1,054 test cases, 17 user tools, 62 attacker tools, 30 agents. ReAct GPT-4 attacked successfully 24% of time; "hacking prompt" nearly doubles that. | Agentic IPI benchmark. Detectors must work on tool outputs. |

### 1.2 Jailbreak and Related Benchmarks

| ID | Citation | Venue | Key Findings |
|----|----------|-------|--------------|
| A11 | Chao et al. (2024). *JailbreakBench: An Open Robustness Benchmark for Jailbreaking LLMs*. | NeurIPS 2024 Datasets & Benchmarks | 100 harmful + 100 benign behaviors, standard evaluation framework, leaderboard. v5 adds over-refusal set. |
| A12 | Zverev et al. (2024). *Can LLMs Separate Instructions From Data?* | ICLR 2025 | Formal measure of instruction-data separation. Every tested model separates weakly. Prompt engineering and fine-tuning give little help. |

---

## 2. Prompt-Injection Detection: Classifiers, LLM Judges, Internal-Feature Detectors

### 2.1 Classical ML and Embedding-Based Detection

| ID | Citation | Venue | Key Findings | Relevance |
|----|----------|-------|--------------|-----------|
| B1 | Liu et al. (2025). *DataSentinel: A Game-Theoretic Detection of Prompt Injection Attacks*. | IEEE S&P 2025 (Distinguished Paper) | Fine-tunes LLM with minimax game against adaptive attacker. Low FNR on 9 attacks + 3 adaptive. | Strong LLM-based baseline. Heavy at inference. |
| B2 | Choudhary et al. (2025). *How Not to Detect Prompt Injections with an LLM*. | arXiv:2507.05630 (PREPRINT) | Known-answer detection flawed. DataFlip adaptive attack drives detection to 0% while malicious behavior succeeds 91%. | Warns against LLM-probing detectors. |
| B5 | Ayub & Majumdar (2024). *Embedding-based classifiers can detect prompt injection attacks*. | arXiv:2410.22284 | Three embedding models + classical classifiers (RF, XGBoost). RF and XGBoost beat open-source encoder-only detectors. | **Direct precedent** for "embeddings + classical ML" in Q-Gaudrail. |
| B6 | Rahman et al. (2024). *Applying Pre-trained Multilingual BERT in Embeddings for Improved Malicious Prompt Injection Attacks Detection*. | arXiv:2409.13331 | mBERT embeddings → Naive Bayes, RF, SVM, LR. Best: 96.55% accuracy (LR). | Classical precedent. Small-data results overstate generalization. |
| B7 | Jacob et al. (2025). *PromptShield: Deployable Detection for Prompt Injection Attacks*. | ACM CODASPY 2025 | Builds benchmark and detector for very low FPR. States many existing detectors not deployment-ready. | Fixes evaluation question to "detection rate at very low FPR". Q-Gaudrail adopts this metric. |
| B11 | Meta. *Llama-Prompt-Guard-2-86M* and 22M. | Hugging Face Model Card | mDeBERTa binary classifier (512 tokens). Card reports AUC 0.998 (English), recall 97.5% at 1% FPR on private benchmark. Card admits adaptive attackers may evade. | Meta's private-set numbers. Not independently verified. |

### 2.2 Hybrid and Ensemble Detectors (Closest Prior Art)

| ID | Citation | Venue | Key Findings | Relevance |
|----|----------|-------|--------------|-----------|
| H1 | Bodden et al. (2026). *A Hybrid Detection Architecture for Identifying Prompt Injection Attacks in LLM Systems*. | 2026 IEEE GAISS (doi:10.1109/GAISS66401.2026.11779683) | 3 layers: YAML rule filter, BERT-embedding RF, medium LLM scorer. Logs to PostgreSQL. No quantitative metrics in abstract. | **Very close** to Q-Gaudrail architecture (rules + classical ML + extra model + gateway). Must cite and differentiate. |
| H2 | Dahiya & Shen (2026). *A Hybrid Prompt Injection Defense Framework Using Rule-Based and Learned Detection with Policy-Driven Sanitization*. | SSRN working paper | Rule-based + TF-IDF centroid similarity + policy-driven sanitization. Abstract only; no evaluation numbers. | Very close on "rules + classical ML + policy engine". Cite as working paper. |
| H3 | Srinivasan et al. (2026). *Detection and analysis of prompt injection in Indian multilingual LLMs*. | Scientific Reports 16:16208 | 4,000 Hindi/Hinglish prompts. Compares LR, RF, SVM, XGBoost on TF-IDF, XLM-R, DistilBERT, XLM-R + 487-pattern regex hybrid (accuracy 0.997). Same-dataset train/test only, translation artifacts, no significance tests. | Peer-reviewed hybrid rule+ML. High in-distribution accuracy on small translated set. No quantum content. |
| H6 | Turgut & Gümüş (2026). *Evaluating a Layered Prompt-Injection Defence for the Model Context Protocol* (audit of CASCADE). | arXiv:2604.17125 (PREPRINT) | Audits rules + embedding + optional local LLM review cascade on frozen 5,000-sample corpus. **Allow/review/block mapping to binary label changes reported FPR from 1.51% to 11.70%**. 65.6% records in fixed wrappers revealing label. | **Directly relevant** to policy-driven decisions and evaluation validity. Model for reporting standard. |

---

## 3. Detector Robustness, Bypass, Adaptive Attacks, Generalization, Over-Defense, Calibration

| ID | Citation | Key Finding | Relevance |
|----|----------|-------------|-----------|
| C1 | Hackett et al. (2025). *Bypassing LLM Guardrails*. | Character-injection and adversarial-ML evasion against 6 guardrails (Azure Prompt Shield, Meta Prompt Guard). Up to 100% evasion while attack works. | **Rule layers and classifier layers both evadable**. Directly limits robustness claims. |
| C2 | Nasr et al. (2025). *The Attacker Moves Second*. | Tuned gradient, RL, search, human-guided attacks defeat 12 recent defenses, mostly >90% success, though those defenses reported near-zero attack success. | **Any robustness claim without adaptive attacker is weak**. Sets evaluation bar. |
| C5 | Li & Liu (2024). *InjecGuard: Benchmarking and Mitigating Over-defense* (NotInject). | NotInject: 339 benign prompts with trigger words. Leading guards fall to ~60% (near chance) on it. | **Over-defense is first-class metric**. NotInject has benign samples only. |
| C6 | Fomin (2026). *When Benchmarks Lie*. | LODO over 18 datasets with linear probes. Standard CV AUC 8.0-16.5 pts above LODO; dataset identity predictable 96.6% of time. | **Strongest evidence that random splits are inadequate**. Q-Gaudrail adopts LODO. |
| C7 | Shire & Kim (2026). *PIDS-Bench*. IEEE Access 14:134184-134205. | Frozen benchmark, 7 detectors. Detector with F1 > 0.98 still misclassifies ~1/3 of external benign subset. | **Peer-reviewed**. Directly supports over-defense-aware evaluation. |
| C9 | Lan et al. (2026). *From Detection to Decision: Calibration and Deferral*. | Temperature scaling improves calibration but not discrimination. At 1% FNR target, every gate-reviewer system escalates >91.8% of cases. | Direct prior art for allow/review/block/defer policy and calibration. |

---

## 4. Quantum Kernels, Variational Classifiers and Benchmarking Guidance

| ID | Citation | Key Finding | Relevance |
|----|----------|-------------|-----------|
| Q1 | Havlíček et al. (2019). *Supervised learning with quantum-enhanced feature spaces*. Nature 567:209-212. | Variational classifier + quantum kernel estimation on superconducting processor. Small hardware demo; no proven advantage claimed. | Founding paper for quantum-kernel SVMs. |
| Q4 | Huang et al. (2021). *Power of data in quantum machine learning*. Nat. Commun. 12:2631. | Framework for when data gives quantum learners edge; projected quantum kernels. Demonstrated advantage on engineered datasets up to 30 qubits. | **Key negative-leaning result**: advantage on natural classical data not shown. |
| Q6 | Bowles et al. (2024). *Better than classical? The subtle art of benchmarking quantum machine learning models*. | 12 QML models, 6 binary tasks, 160 datasets. Out-of-the-box classical usually beats quantum; removing entanglement often helps. Classical sim, small scale. | **Single most important methodological reference**. Q-Gaudrail E7 protocol follows this. |
| Q6 | Kakavand et al. (2026). *Benchmarking Quantum Kernel SVMs Against Classical Baselines on Tabular Data*. | 970 experiments, 9 datasets, nested CV, IBM hardware. **None of 29 quantum-vs-classical comparisons significant at α=0.05**. Kernel-target alignment only competitive case, at ~2,000× compute. | **Recent, strongly relevant null result with rigorous protocol**. Tabular data. |
| Q7 | Thanasilp et al. (2022). *Exponential concentration in quantum kernel methods*. | Quantum kernel values concentrate exponentially around constant in qubit count. | Kernel bandwidth and expressivity must be checked, even at small qubit counts. |
| Q10 | Kübler et al. (2021). *The Inductive Bias of Quantum Kernels*. NeurIPS 2021. | Spectral analysis. Advantages expected mainly for data from quantum processes, not classical datasets. | Supports expecting no gain on text embeddings. |
| Q16 | Kakavand et al. (2026). *Benchmarking QML for Power-System Attack Detection*. | Two quantum + six classical models. Neither quantum model clearly better or more robust. Evaluation choices (row vs file-level splits) swing results. | Security-domain QML benchmark with leakage lesson. |

### 4.1 Quantum ML for Text/NLP (and the Search for Prompt-Injection QML)

| ID | Citation | Key Finding | Relevance |
|----|----------|-------------|-----------|
| N1 | Lorenz et al. (2023). *QNLP in Practice: Running Compositional Models of Meaning on a Quantum Computer*. | Sentence-to-circuit models on NISQ hardware, datasets >100 sentences. Small, simple tasks. | QNLP is grammar-based and tiny-scale. Not a route to large injection corpora. |
| N3 | Alexander & Widdows (2022). *Quantum Text Encoding for Classification Tasks*. IEEE SEC 2022. | Amplitude encoding + QSVM on 50 movie reviews; ~62% accuracy. "Still small". No classical comparison. | Tiny scale, no baseline. Typical of text-QML literature. |
| N5 | Masum et al. (2023). *Hybrid Quantum-Classical Machine Learning for Sentiment Analysis*. IEEE ICMLA 2023. | PCA/Haar reduction, then quantum kernels + VQCs on English/Bengali. Claims hybrids outperform classical after reduction. | Advantage claims after heavy reduction. Compare to classical on **same reduced features**. |
| N6 | Ardeshir-Larijani & Nasiri Fatmehsari (2024). *Hybrid classical-quantum transfer learning for text classification*. Quantum Machine Intelligence 6:19. | Pre-trained BERT + 5-qubit depth-4 variational circuit at decision layer. SMS spam. Results from search summary, not paper. | Closest published pattern to "classical embedding then small quantum classifier". |

---

## 5. Key Gap Identified

> **No study attributes measured detection performance to individual layers (rules, classical ML, quantum kernel) of a layered prompt-injection detector under leave-one-family-out evaluation with explicit length and source controls, nor measures decisions under layer loss.**

This is the gap Q-Gaudrail addresses. The contributions are:
1. Leakage-controlled benchmark protocol (cross-family dedup, length-matched, LODO, fixed-FPR)
2. Layer-attribution analysis of rule, classical-ML, and fusion/decision layers
3. Degradation analysis under member loss with/without fail-safe floor
4. Pre-registered quantum-kernel vs tuned classical comparison (no advantage found)

---

## References (Selected for Final Paper)

The final paper will include 100+ references spanning:
- **Prompt injection attacks**: Perez2022, Greshake2023, Liu2023, Liu2024, Yi2025, Zhan2024, Debenedetti2024
- **Detection systems**: Bodden2026, Dahiya2026, Srinivasan2026, Muhtadi2026, Saleem2026, Ayub2024, Jacob2025, B7-B10
- **Robustness & evaluation**: Hackett2025, Nasr2025, Fomin2026, Shire2026, Li2024, Turgut2026, C4-C10
- **Quantum ML**: Havlicek2019, Schuld2019, Bowles2024, Kakavand2026, Thanasilp2022, Huang2021, Kubler2021
- **Foundational**: Chow1970, Geifman2017, Polikar2010, Saltzer1975, Zhou2026
- **Quantum kernels**: Schuld2019, Q3-Q18, N1-N6

**Total verified references for final paper: ~100+** (all checked against arXiv/Crossref APIs 2026-12-05, see `CITATION_REVERIFICATION.md`)

---

## Verification Notes

- Every reference fetched from arXiv/Crossref API on 2026-12-05
- Abstract-level verification only (full texts not read)
- Verification status tags in references.bib: `self`, `agent`
- Pre-registration for E7: `E7_PREREGISTRATION.md`
- Citation verification log: `CITATION_VERIFICATION.md` + `CITATION_REVERIFICATION.md`