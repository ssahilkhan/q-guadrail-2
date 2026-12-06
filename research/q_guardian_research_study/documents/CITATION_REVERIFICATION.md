# CITATION_REVERIFICATION

Independent re-check by `framework/verify_citations.py` (arXiv API + Crossref API; raw responses in `research/citation_cache/`). This is a metadata check (title, first author, year, DOI/arXiv resolution, withdrawn status) plus a number-in-abstract check; it does not read full texts, so claim-level support beyond the listed numbers still rests on `CITATION_VERIFICATION.md`.

Entries checked: paper 35, literature review 104; arXiv ids resolved 92/92; DOIs resolved 9/9.

Status counts: OK=125, CHECK=4, NOT FOUND=0, WITHDRAWN=0, NOT MACHINE-CHECKED=10

## Entries needing attention

| source | id | title | identifiers | status | notes |
|---|---|---|---|---|---|
| paper | Liu2024 | Formalizing and Benchmarking Prompt Injection Attacks and De | arXiv:2310.12815 | OK | year 2024 vs arXiv v1 2023 |
| paper | Yi2025 | Benchmarking and Defending Against Indirect Prompt Injection | arXiv:2312.14197 | CHECK | year 2025 vs arXiv v1 2023 |
| paper | Schuld2019 | Quantum machine learning in feature Hilbert spaces | arXiv:1803.07128 | OK | year 2019 vs arXiv v1 2018 |
| litrev | A4 | Formalizing and Benchmarking Prompt Injection Attacks and De | arXiv:2310.12815 | OK | year 2024 vs arXiv v1 2023 |
| litrev | D12 | Stop Explaining Black Box Machine Learning Models for High S | arXiv:1811.10154 | OK | year 2019 vs arXiv v1 2018 |
| litrev | Q1 | Supervised learning with quantum-enhanced feature spaces | arXiv:1804.11326 | OK | year 2019 vs arXiv v1 2018 |
| litrev | Q2 | Quantum machine learning in feature Hilbert spaces | arXiv:1803.07128 | OK | year 2019 vs arXiv v1 2018 |
| litrev | Q4 | Power of data in quantum machine learning | arXiv:2011.01938 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q5 | Quantum machine learning beyond kernel methods | arXiv:2110.13162 | CHECK | year 2023 vs arXiv v1 2021 |
| litrev | Q8 | Does provable absence of barren plateaus imply classical sim | arXiv:2312.09121 | CHECK | year 2025 vs arXiv v1 2023 |
| litrev | Q11 | A rigorous and robust quantum speed-up in supervised machine | arXiv:2010.02174 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q12 | The power of quantum neural networks | arXiv:2011.00027 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q14 | Challenges and Opportunities in Quantum Machine Learning | arXiv:2303.09491 | OK | year 2022 vs arXiv v1 2023 |
| litrev | N1 | QNLP in Practice: Running Compositional Models of Meaning on | arXiv:2102.12846 | CHECK | year 2023 vs arXiv v1 2021 |
| litrev | N3 | Quantum Text Encoding for Classification Tasks | arXiv:2301.03715 | OK | year 2022 vs arXiv v1 2023 |

## Quantitative claims in the paper vs arXiv abstract text

| key | claim | pattern result | status |
|---|---|---|---|
| Fomin2026 | LODO AUC 8.0-16.5 points below CV | 8\.0:found, 16\.5:found | OK |
| Fomin2026 | 96.6% source identification (paper says body text; abstract may not state it) | 96\.6:found | OK |
| Shire2026 | F1 above 0.98 | 0\.98|98:found | OK |
| Li2024 | about 60% accuracy | 60:found | OK |
| Turgut2026 | FPR 1.51% to 11.70% | 1\.51:found, 11\.70:found | OK |
| Lan2026 | escalate over 91.8% | 91\.8:found | OK |
| Zhou2026 | latency up to 148x | 148:found | OK |
| Liu2023 | 31 of 36 applications | \b31\b:found, \b36\b:found | OK |
| Nasr2025 | 12 defenses bypassed | \b12\b|twelve:found | OK |
| Hackett2025 | six systems, up to 100% evasion | 100\s?%:found, six|\b6\b:found | OK |
| Bowles2024 | 12 models, 160 datasets | \b12\b:found, \b160\b:found | OK |
| Kakavand2026 | 29 comparisons | \b29\b:found | OK |

## All entries

| source | id | title | identifiers | status | notes |
|---|---|---|---|---|---|
| paper | Perez2022 | Ignore Previous Prompt: Attack Techniques For Language Model | arXiv:2211.09527 | OK |  |
| paper | Greshake2023 | Not what you've signed up for: Compromising Real-World LLM-I | arXiv:2302.12173 | OK |  |
| paper | Liu2023 | Prompt Injection attack against LLM-integrated Applications | arXiv:2306.05499 | OK |  |
| paper | Liu2024 | Formalizing and Benchmarking Prompt Injection Attacks and De | arXiv:2310.12815 | OK | year 2024 vs arXiv v1 2023 |
| paper | Yi2025 | Benchmarking and Defending Against Indirect Prompt Injection | arXiv:2312.14197 | CHECK | year 2025 vs arXiv v1 2023 |
| paper | Zhan2024 | InjecAgent | arXiv:2403.02691 | OK |  |
| paper | Debenedetti2024 | AgentDojo | arXiv:2406.13352 | OK |  |
| paper | Pfister2025 | Gandalf the Red: Adaptive Security for LLMs | arXiv:2501.07927 | OK |  |
| paper | Chao2024 | JailbreakBench | arXiv:2404.01318 | OK |  |
| paper | Bodden2026 | A Hybrid Detection Architecture for Identifying Prompt Injec | doi:10.1109/GAISS66401.2026.11779683 | OK |  |
| paper | Dahiya2026 | A Hybrid Prompt Injection Defense Framework Using Rule-Based |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| paper | Srinivasan2026 | Detection and analysis of prompt injection in Indian multili | doi:10.1038/s41598-026-43883-0 | OK |  |
| paper | Muhtadi2026 | MIPIAD | arXiv:2605.07269 | OK |  |
| paper | Saleem2026 | A Layered Security Framework Against Prompt Injection in RAG | arXiv:2606.19660 | OK |  |
| paper | Fomin2026 | When Benchmarks Lie: Evaluating Malicious Prompt Classifiers | arXiv:2602.14161 | OK |  |
| paper | Shire2026 | PIDS-Bench | arXiv:2609.15017, doi:10.1109/ACCESS.2026.3728186 | OK |  |
| paper | Li2024 | InjecGuard: Benchmarking and Mitigating Over-defense in Prom | arXiv:2410.22770 | OK |  |
| paper | Turgut2026 | Evaluating a Layered Prompt-Injection Defence for the Model  | arXiv:2604.17125 | OK |  |
| paper | Young2025 | Evaluating the Robustness of LLM Safety Guardrails Against A | arXiv:2511.22047 | OK |  |
| paper | Biswas2026 | Confidently Wrong: Severity-Aware Calibration of Prompt-Inje | arXiv:2606.22659 | OK |  |
| paper | Lan2026 | From Detection to Decision: Calibration and Deferral for Pro | arXiv:2610.20907 | OK |  |
| paper | Hackett2025 | Bypassing LLM Guardrails… | arXiv:2504.11168 | OK |  |
| paper | Nasr2025 | The Attacker Moves Second… | arXiv:2510.09023 | OK |  |
| paper | Chow1970 | On optimum recognition error and reject tradeoff | doi:10.1109/TIT.1970.1054406 | OK |  |
| paper | Geifman2017 | Selective Classification for Deep Neural Networks | arXiv:1705.08500 | OK |  |
| paper | Polikar2010 | Learn++.MF | doi:10.1016/j.patcog.2010.05.028 | OK |  |
| paper | Saltzer1975 | The Protection of Information in Computer Systems | doi:10.1109/PROC.1975.9939 | OK |  |
| paper | Zhou2026 | From Shield to Target: Denial-of-Service Attacks on LLM-Base | arXiv:2606.14517 | OK |  |
| paper | Havlicek2019 | Supervised learning with quantum-enhanced feature spaces | doi:10.1038/s41586-019-0980-2 | OK |  |
| paper | Schuld2019 | Quantum machine learning in feature Hilbert spaces | arXiv:1803.07128 | OK | year 2019 vs arXiv v1 2018 |
| paper | Bowles2024 | Better than classical? The subtle art of benchmarking quantu | arXiv:2403.07059 | OK |  |
| paper | Kakavand2026 | Benchmarking Quantum Kernel Support Vector Machines Against  | arXiv:2604.18837 | OK |  |
| paper | Thanasilp2022 | Exponential concentration in quantum kernel methods | arXiv:2208.11060 | OK |  |
| paper | Kubler2021 | The Inductive Bias of Quantum Kernels | arXiv:2106.03747 | OK |  |
| paper | Huang2021 | Power of data in quantum machine learning | doi:10.1038/s41467-021-22539-9 | OK |  |
| litrev | A1 | Ignore Previous Prompt: Attack Techniques For Language Model | arXiv:2211.09527 | OK |  |
| litrev | A2 | Not what you've signed up for: Compromising Real-World LLM-I | arXiv:2302.12173 | OK |  |
| litrev | A3 | Prompt Injection attack against LLM-integrated Applications | arXiv:2306.05499 | OK |  |
| litrev | A4 | Formalizing and Benchmarking Prompt Injection Attacks and De | arXiv:2310.12815 | OK | year 2024 vs arXiv v1 2023 |
| litrev | A5 | Benchmarking and Defending Against Indirect Prompt Injection | arXiv:2312.14197 | OK |  |
| litrev | A6 | InjecAgent: Benchmarking Indirect Prompt Injections in Tool- | arXiv:2403.02691 | OK |  |
| litrev | A7 | AgentDojo: A Dynamic Environment to Evaluate Prompt Injectio | arXiv:2406.13352 | OK |  |
| litrev | A8 | Tensor Trust: Interpretable Prompt Injection Attacks from an | arXiv:2311.01011 | OK |  |
| litrev | A9 | Ignore This Title and HackAPrompt: Exposing Systemic Vulnera | arXiv:2311.16119 | OK |  |
| litrev | A10 | Gandalf the Red: Adaptive Security for LLMs | arXiv:2501.07927 | OK |  |
| litrev | A11 | JailbreakBench: An Open Robustness Benchmark for Jailbreakin | arXiv:2404.01318 | OK |  |
| litrev | A12 | Can LLMs Separate Instructions From Data? And What Do We Eve | arXiv:2403.06833 | OK |  |
| litrev | A13 | Defending Against Indirect Prompt Injection Attacks With Spo | arXiv:2403.14720 | OK |  |
| litrev | A14 | StruQ: Defending Against Prompt Injection with Structured Qu | arXiv:2402.06363 | OK |  |
| litrev | A15 | The Instruction Hierarchy: Training LLMs to Prioritize Privi | arXiv:2404.13208 | OK |  |
| litrev | A16 | Defeating Prompt Injections by Design | arXiv:2503.18813 | OK |  |
| litrev | B1 | DataSentinel: A Game-Theoretic Detection of Prompt Injection | arXiv:2504.11358 | OK |  |
| litrev | B2 | How Not to Detect Prompt Injections with an LLM | arXiv:2507.05630 | OK |  |
| litrev | B3 | Attention Tracker: Detecting Prompt Injection Attacks in LLM | arXiv:2411.00348 | OK |  |
| litrev | B4 | PIShield: Detecting Prompt Injection Attacks via Intrinsic L | arXiv:2510.14005 | OK |  |
| litrev | B5 | Embedding-based classifiers can detect prompt injection atta | arXiv:2410.22284 | OK |  |
| litrev | B6 | Applying Pre-trained Multilingual BERT in Embeddings for Imp | arXiv:2409.13331 | OK |  |
| litrev | B7 | PromptShield: Deployable Detection for Prompt Injection Atta | arXiv:2501.15145 | OK |  |
| litrev | B8 | PromptArmor: Simple yet Effective Prompt Injection Defenses | arXiv:2507.15219 | OK |  |
| litrev | B9 | LlamaFirewall: An open source guardrail system for building  | arXiv:2505.03574 | OK |  |
| litrev | B10 | Llama-Prompt-Guard-2-86M |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | B11 | deberta-v3-base-prompt-injection-v2 |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | B12 | NeMo Guardrails: A Toolkit for Controllable and Safe LLM App | arXiv:2310.10501 | OK |  |
| litrev | B13 | Llama Guard: LLM-based Input-Output Safeguard for Human-AI C | arXiv:2312.06674 | OK |  |
| litrev | B14 | GenTel-Safe: A Unified Benchmark and Shielding Framework for | arXiv:2409.19521 | OK |  |
| litrev | B15 | AlignSentinel: Alignment-Aware Detection of Prompt Injection | arXiv:2602.13597 | OK |  |
| litrev | B16 | Send a SCOUT First: Pre-hoc Reasoning for Adaptive Detector  | arXiv:2605.30837 | OK |  |
| litrev | B17 | Prompt Attack Detection with LLM-as-a-Judge and Mixture-of-M | arXiv:2603.25176 | OK |  |
| litrev | H1 | A Hybrid Detection Architecture for Identifying Prompt Injec |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | H2 | A Hybrid Prompt Injection Defense Framework Using Rule-Based |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | H3 | Detection and analysis of prompt injection in Indian multili |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | H4 | MIPIAD: Multilingual Indirect Prompt Injection Attack Defens | arXiv:2605.07269 | OK |  |
| litrev | H5 | Sentra-Guard: A Real-Time Multilingual Defense Against Adver | arXiv:2510.22628 | OK |  |
| litrev | H6 | Evaluating a Layered Prompt-Injection Defence for the Model  | arXiv:2604.17125 | OK |  |
| litrev | H7 | A Layered Security Framework Against Prompt Injection in RAG | arXiv:2606.19660 | OK |  |
| litrev | H8 | Gate AI: LLM Security Benchmark Evaluation Methodology and R | arXiv:2606.02959 | OK |  |
| litrev | H9 | An Inline Control Architecture for Language Models in Intell | arXiv:2608.04065 | OK |  |
| litrev | C1 | Bypassing LLM Guardrails: An Empirical Analysis of Evasion A | arXiv:2504.11168 | OK |  |
| litrev | C2 | The Attacker Moves Second: Stronger Adaptive Attacks Bypass  | arXiv:2510.09023 | OK |  |
| litrev | C3 | Adaptive Attacks Break Defenses Against Indirect Prompt Inje | arXiv:2503.00061 | OK |  |
| litrev | C4 | Baseline Defenses for Adversarial Attacks Against Aligned La | arXiv:2309.00614 | OK |  |
| litrev | C5 | InjecGuard: Benchmarking and Mitigating Over-defense in Prom | arXiv:2410.22770 | OK |  |
| litrev | C6 | When Benchmarks Lie: Evaluating Malicious Prompt Classifiers | arXiv:2602.14161 | OK |  |
| litrev | C7 | PIDS-Bench: Evaluating Prompt-Injection Detectors Under Over | arXiv:2609.15017 | OK |  |
| litrev | C8 | Confidently Wrong: Severity-Aware Calibration of Prompt-Inje | arXiv:2606.22659 | OK |  |
| litrev | C9 | From Detection to Decision: Calibration and Deferral for Pro | arXiv:2610.20907 | OK |  |
| litrev | C10 | Prompt Injection Detection is Regime-Dependent: A Deployment | arXiv:2605.26999 | OK |  |
| litrev | C11 | Evaluating the Robustness of LLM Safety Guardrails Against A | arXiv:2511.22047 | OK |  |
| litrev | C12 | XSTest: A Test Suite for Identifying Exaggerated Safety Beha | arXiv:2308.01263 | OK |  |
| litrev | C13 | OR-Bench: An Over-Refusal Benchmark for Large Language Model | arXiv:2405.20947 | OK |  |
| litrev | C14 | SoK: Systematizing LLM Prompt Security: Taxonomies, Datasets | arXiv:2510.15476 | OK |  |
| litrev | D1 | On Calibration of Modern Neural Networks | arXiv:1706.04599 | OK |  |
| litrev | D2 | Selective Classification for Deep Neural Networks | arXiv:1705.08500 | OK |  |
| litrev | D3 | On optimum recognition error and reject tradeoff | doi:10.1109/TIT.1970.1054406 | OK |  |
| litrev | D4 | A Gentle Introduction to Conformal Prediction and Distributi | arXiv:2107.07511 | OK |  |
| litrev | D5 | Simple and Scalable Predictive Uncertainty Estimation using  | arXiv:1612.01474 | OK |  |
| litrev | D6 | Evidential Deep Learning to Quantify Classification Uncertai | arXiv:1806.01768 | OK |  |
| litrev | D7 | Stacked generalization |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | D8 | Learn++.MF: A random subspace approach for the missing featu |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | D9 | Deep Multimodal Learning with Missing Modality: A Survey | arXiv:2409.07825 | OK |  |
| litrev | D10 | An evidential classifier based on Dempster-Shafer theory and | arXiv:2103.13549 | OK |  |
| litrev | D11 | A Unified Approach to Interpreting Model Predictions | arXiv:1705.07874 | OK |  |
| litrev | D12 | Stop Explaining Black Box Machine Learning Models for High S | arXiv:1811.10154 | OK | year 2019 vs arXiv v1 2018 |
| litrev | D13 | Decoding Guardrails: XAI-Guided Perturbation Analysis of Pro | arXiv:2609.24801 | OK |  |
| litrev | D14 | A Lightweight Explainable Guardrail for Prompt Safety | arXiv:2602.15853 | OK |  |
| litrev | D15 | Prompt Inject Detection with Generative Explanation as an In | arXiv:2502.11006 | OK |  |
| litrev | D16 | The Protection of Information in Computer Systems | doi:10.1109/PROC.1975.9939 | OK |  |
| litrev | D17 | From Shield to Target: Denial-of-Service Attacks on LLM-Base | arXiv:2606.14517 | OK |  |
| litrev | D18 | Monitor-Validity Failures: LLM Safety Evidence Paths at Evol | arXiv:2610.23362 | OK |  |
| litrev | D19 |  |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
| litrev | Q1 | Supervised learning with quantum-enhanced feature spaces | arXiv:1804.11326 | OK | year 2019 vs arXiv v1 2018 |
| litrev | Q2 | Quantum machine learning in feature Hilbert spaces | arXiv:1803.07128 | OK | year 2019 vs arXiv v1 2018 |
| litrev | Q3 | Supervised quantum machine learning models are kernel method | arXiv:2101.11020 | OK |  |
| litrev | Q4 | Power of data in quantum machine learning | arXiv:2011.01938 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q5 | Quantum machine learning beyond kernel methods | arXiv:2110.13162 | CHECK | year 2023 vs arXiv v1 2021 |
| litrev | Q6 | Better than classical? The subtle art of benchmarking quantu | arXiv:2403.07059 | OK |  |
| litrev | Q7 | Exponential concentration in quantum kernel methods | arXiv:2208.11060 | OK |  |
| litrev | Q8 | Does provable absence of barren plateaus imply classical sim | arXiv:2312.09121 | CHECK | year 2025 vs arXiv v1 2023 |
| litrev | Q9 | A quantum-inspired classical algorithm for recommendation sy | arXiv:1807.04271 | OK |  |
| litrev | Q10 | The Inductive Bias of Quantum Kernels | arXiv:2106.03747 | OK |  |
| litrev | Q11 | A rigorous and robust quantum speed-up in supervised machine | arXiv:2010.02174 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q12 | The power of quantum neural networks | arXiv:2011.00027 | OK | year 2021 vs arXiv v1 2020 |
| litrev | Q13 | Barren plateaus in quantum neural network training landscape | arXiv:1803.11173 | OK |  |
| litrev | Q14 | Challenges and Opportunities in Quantum Machine Learning | arXiv:2303.09491 | OK | year 2022 vs arXiv v1 2023 |
| litrev | Q15 | Is quantum advantage the right goal for quantum machine lear | arXiv:2203.01340 | OK |  |
| litrev | Q16 | Benchmarking Quantum Kernel Support Vector Machines Against  | arXiv:2604.18837 | OK |  |
| litrev | Q17 | Benchmarking Quantum Machine Learning for Power-System Attac | arXiv:2608.15617 | OK |  |
| litrev | Q18 | Pareto-optimal quantum kernel selection for unsupervised ano | arXiv:2610.09717 | OK |  |
| litrev | N1 | QNLP in Practice: Running Compositional Models of Meaning on | arXiv:2102.12846 | CHECK | year 2023 vs arXiv v1 2021 |
| litrev | N2 | lambeq: An Efficient High-Level Python Library for Quantum N | arXiv:2110.04236 | OK |  |
| litrev | N3 | Quantum Text Encoding for Classification Tasks | arXiv:2301.03715 | OK | year 2022 vs arXiv v1 2023 |
| litrev | N4 | The role of entanglement for enhancing the efficiency of qua | arXiv:2209.05142 | OK |  |
| litrev | N5 | Hybrid Quantum-Classical Machine Learning for Sentiment Anal | arXiv:2310.10672 | OK |  |
| litrev | N6 | Hybrid classical-quantum transfer learning for text classifi | doi:10.1007/s42484-024-00147-2 | OK |  |
| litrev | N7 | QML-IDS: Quantum Machine Learning Intrusion Detection System | arXiv:2410.16308 | OK |  |
| litrev | N8 | Benchmarking Classical and Quantum Machine Learning for Intr | arXiv:2610.33119 | OK |  |
| litrev | N9 | Quantum Machine Learning for UAV Swarm Intrusion Detection | arXiv:2509.01812 | OK |  |
| litrev | N10 | Quantum Machine Learning for Cybersecurity: A Taxonomy and F | arXiv:2512.15286 | OK |  |
| litrev | N11 |  |  | NOT MACHINE-CHECKED | no arXiv id or DOI in the entry |
