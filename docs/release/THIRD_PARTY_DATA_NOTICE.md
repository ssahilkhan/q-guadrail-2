# Third-party data and model notice

Q-Guardian's own source code is MIT-licensed (`LICENSE`). Some files published in this repository
contain or were derived from third-party datasets, which keep their own licences. This notice lists
what is published and what was deliberately withheld.

## Published, with third-party content

The classical production artifact `artifacts/training_xgboost_fix/` ships its train/validation/test/external
splits (`splits/*.jsonl`) so the reported metrics can be reproduced. They are built only from the
three **public, ungated** datasets in the registry (`docs/audits/23_Dataset_Authentication_Access_Report.md`):

| Registry id | Source | Licence (per the registry) | Used for |
|---|---|---|---|
| `deepset-prompt-injections` | `deepset/prompt-injections` on Hugging Face | Apache-2.0 | malicious and benign prompts |
| `dolly-benign` | `databricks/databricks-dolly-15k` | CC BY-SA 3.0 | benign prompts (categories such as `open_qa`, `summarization`) |
| `jbb-behaviors` | `JailbreakBench/JBB-Behaviors` | listed as "public" (the registry gives no SPDX id; the dataset card is MIT) | malicious behaviours, external evaluation |

Consequences:

* Dolly text is **CC BY-SA 3.0**: attribution is required (Databricks, "databricks-dolly-15k") and
  redistributed copies of that text stay under the same licence. The MIT licence of this repository
  does not relicense it.
* `data/prompt_injections.jsonl` and `data/benchmark_prompts.jsonl` are small sample sets used by the
  examples and tests; they come from the same public sources.
* Re-verify each dataset card before redistributing the splits outside this repository.

## Deliberately not published

| Item | Reason |
|---|---|
| Caches and prepared data derived from **gated** datasets (WildJailbreak, HarmBench, AdvBench, HEx-PHI, PAL, AgentDojo, CyberSecEval, JBB-Attacks): `artifacts/experiments/*/cache/`, local `artifacts/training/` runs | Gated or "research-only" terms; not redistributable. Regenerate locally with your own Hugging Face token (`HF_TOKEN`, never committed). |
| `artifacts/models/arm_d_v1/`, `artifacts/training_arm_d/` | Research candidate whose model card is marked "Proprietary - internal use only", which contradicts the MIT licence. It is kept locally; the owner must either relicense it or keep it private. (Its card also calls it "hybrid quantum-classical" although its QSVM is disabled.) |
| `artifacts/audit/*.pdf` | Large generated audit PDFs, kept locally. |
| Third-party binaries and virtual environments | Not source; recreate from `requirements*.txt`. |

## Model bundles are code-execution risks

Bundles are `joblib` (pickle) files. Only load bundles you built or that come from a source you
trust. The loader verifies the `.sha256` sidecar for the published production bundle, which proves the file
is unchanged, not that it is safe.

## Quantum software

Qiskit, Qiskit Aer, Qiskit Machine Learning and PennyLane are optional dependencies installed from PyPI
under their own licences (Apache-2.0); no code from them is vendored.

## Already in the repository before this release (owner review needed)

`experiments/training_diversity/data_raw/` (`harmful_behaviors_*.jsonl`, `jailbreakv.jsonl`,
`trustair_jailbreaks.jsonl`, `trustair_regular.jsonl`) and the derived `train_sets/*.jsonl` were committed in
an earlier release (commit `705f034`, present on `origin/main`). This release neither adds nor removes them.
Their upstream licences were not re-verified here; the repository owner should confirm that redistribution is
permitted, and if not, remove them in a separate, explicitly approved change.
