# Q-Gaudrail Reproducibility Guide

**Generated**: 2026-12-11  
**Version**: 1.0 (aligned with `benchmark_v1`, revision `914dec0`)  
**Purpose**: Enable exact reproduction of all experiments E1-E7

---

## 1. Environment Setup

### 1.1 Required Software
| Component | Version | Notes |
|-----------|---------|-------|
| Python | 3.13.17 | Required |
| numpy | 2.5.1 | |
| scikit-learn | 1.9.0 | |
| xgboost | 2.1.3 | Optional (classical ML) |
| pennylane | 0.45.1 | Optional (quantum feature maps) |
| qiskit | 1.2.4 | Optional (Qiskit Aer backend) |
| qiskit-aer | 0.14.1 | Optional (Aer simulator) |
| qiskit-ibm-runtime | 0.28.0 | Optional (IBM Quantum hardware) |
| sentence-transformers | 2.2.2 | Optional (semantic embeddings) |
| pandas | 2.2.2 | |
| PyYAML | 6.0.1 | |

### 1.2 Installation
```bash
# Core dependencies
pip install -r envs/requirements-research.lock.txt

# Optional quantum dependencies
pip install qiskit qiskit-aer qiskit-ibm-runtime pennylane

# Optional semantic embeddings
pip install sentence-transformers
```

### 1.3 Environment Variables
```bash
# Required for ML threshold override
export QG_ML_ANOMALY_THRESHOLD=0.5

# Optional: IBM Quantum token (for hardware runs)
export IBM_QUANTUM_TOKEN=<your_token>

# Optional: Model artifact override
export QGUARDIAN_MODEL_LABEL=campaign_model_v2/model
```

---

## 2. Benchmark Reproduction

### 2.1 Build Benchmark from Source
```bash
cd D:\Projects\Quantum\Q_Gaudrail_research
python -m framework.build_benchmark
```

**Output**: `data/benchmark_v1.parquet` (SHA-256: `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`)

### 2.2 Verify Benchmark Integrity
```bash
python -m framework.audit_benchmark
```

**Expected Output**: "0 cross-family near-duplicates at cosine ≥ 0.90"

### 2.3 Benchmark Manifest
- File: `data/benchmark_v1_manifest.json`
- Contains: family row counts, SHA-256, seed, license info

---

## 3. Running Experiments

### 3.1 Prerequisites
```bash
# Ensure benchmark exists
ls data/benchmark_v1.parquet

# Ensure lockfile matches
pip install -r envs/requirements-research.lock.txt
```

### 3.2 Experiment Commands

#### E1: Rule-Only Baseline
```bash
python -m framework.run_experiment --experiment E1_rules_only
# Output: runs/20261205_175756_E1_rules_only/
```

#### E2: LODO Scoring (5 seeds)
```bash
for seed in 20261205 20261206 20261207 20261208 20261209; do
    python -m framework.run_experiment --experiment E2_scores --seed $seed
done
# Output: runs/20261205_181802_E2_scores_seed20261205/ ... _seed20261209/
```

#### E4: Length-Only Baseline
```bash
python -m framework.run_experiment --experiment E4_length_only_baseline
```

#### E3-E6: Analysis (E2-E6 results)
```bash
python -m framework.run_experiment --experiment E3E6_analysis
```

#### E5: Paired Layer Contrasts
```bash
python -m framework.run_experiment --experiment E5_paired_layer_contrasts
```

#### E7: Quantum vs Classical (Within-Family)
```bash
python -m framework.run_experiment --experiment E7_qkernel_infam
```

#### E7: Quantum vs Classical (LODO)
```bash
python -m framework.run_experiment --experiment E7_qkernel_lodo
```

#### E7: Analysis
```bash
python -m framework.run_experiment --experiment E7_analysis
```

### 3.3 Run All Experiments (Sequential)
```bash
python -m framework.run_all_experiments
```

---

## 4. Reproducing Tables & Figures

### 4.1 Generate All Tables
```bash
python -m framework.make_tables
```
**Output**: `research/FIGURES_AND_TABLES.md` (auto-generated, do not edit by hand)

### 4.2 Verify Table Numbers
```bash
python -m framework.check_tables
```

---

## 5. Key Artifacts & Checksums

| Artifact | Path | SHA-256 |
|----------|------|---------|
| Benchmark | `data/benchmark_v1.parquet` | `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c` |
| Length AUC | `data/length_auc.csv` | — |
| E1 Rules Only | `runs/20261205_175756_E1_rules_only/metrics.json` | — |
| E2 Seeds (5) | `runs/20261205_181802_E2_scores_seed*/metrics.json` | — |
| E3-E6 Analysis | `runs/20261205_184328_E3E6_analysis/metrics.json` | — |
| E5 Layer Contrasts | `runs/20261205_185849_E5_paired_layer_contrasts/metrics.json` | — |
| E7 In-Family | `runs/20261205_212101_E7_qkernel_infam/metrics.json` | — |
| E7 LODO | `runs/20261205_215849_E7_qkernel_lodo/metrics.json` | — |
| E7 Analysis | `runs/20261205_222411_E7_analysis/e7_tables.md` | — |

### 5.1 Integrity Verification
```bash
# Verify benchmark SHA-256
python -c "
import hashlib
with open('data/benchmark_v1.parquet', 'rb') as f:
    print(hashlib.sha256(f.read()).hexdigest())
"
# Expected: 5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c
```

---

## 6. Running the Paper Build

### 6.1 LaTeX Build
```bash
cd paper
latexmk -pdf main.tex
```
**Output**: `main.pdf` (Q-Guardian paper)

### 6.2 Citation Verification
```bash
# Verify all citations against arXiv/Crossref
python -m framework.verify_citations
```
**Output**: `CITATION_VERIFICATION.md`

### 6.3 Citation Re-verification
```bash
python -m framework.reverify_citations
```
**Output**: `CITATION_REVERIFICATION.md`

---

## 6. Hardware Execution (Not Part of E7)

### 6.1 Prerequisites
- IBM Quantum account with `ibm_fez` access
- `IBM_QUANTUM_TOKEN` environment variable set
- `qiskit-ibm-runtime` installed

### 6.2 Submit Hardware Jobs
```bash
python -m framework.submit_hardware_jobs
```
**Output**: `artifacts/hardware_runs/real_qpu_5prompts.json`

**Note**: Hardware execution is **not** part of E7 protocol (simulation only). Documented in `docs/quantum/hardware/REAL_QPU_EXECUTION_EVIDENCE.md`.

---

## 6. Troubleshooting

| Issue | Solution |
|-------|----------|
| `qiskit-aer` not available | Install: `pip install qiskit-aer` or use `local-simulator` fallback |
| `xgboost` not installed | Install: `pip install xgboost` or disable in config |
| `sentence-transformers` missing | Install: `pip install sentence-transformers` or set `use_semantic_embedding=False` |
| IBM Quantum token invalid | Check `IBM_QUANTUM_TOKEN` env var; ensure account has `ibm_fez` access |
| Benchmark SHA mismatch | Re-run `python -m framework.build_benchmark` |
| Citation verification fails | Check internet access; re-run `verify_citations.py` |
| `pathlib.WindowsPath` error on Linux | Run `python -m framework._install_pickle_compat` before loading checkpoints |

---

## 7. Key File Locations

| Category | Path |
|----------|------|
| Benchmark data | `data/` |
| Experiment runs | `runs/` |
| Framework code | `framework/` |
| Paper source | `paper/main.tex` |
| Research docs | `research/` |
| Documentation | `docs/` |
| Artifacts (models, hardware) | `artifacts/` |
| Lockfile | `envs/requirements-research.lock.txt` |

---

## 8. Quick Verification Checklist

Before claiming reproduction:

- [ ] `python -m framework.audit_benchmark` → "0 cross-family near-duplicates"
- [ ] `python -m framework.run_experiment --experiment E1_rules_only` → produces `runs/..._E1_rules_only/metrics.json`
- [ ] `python -m framework.run_experiment --experiment E2_scores --seed 20261205` → produces metrics
- [ ] `python -m framework.make_tables` → generates `FIGURES_AND_TABLES.md`
- [ ] `latexmk -pdf paper/main.tex` → produces `main.pdf`
- [ ] Benchmark SHA-256 matches `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`
- [ ] `git log --oneline -1` shows `b9c1b4d` (or later with these changes)

---

*End of Reproducibility Guide*