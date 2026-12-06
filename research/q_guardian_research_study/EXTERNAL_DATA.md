# External datasets: locations and retrieval requirements

**No third-party or raw dataset is redistributed in this repository.** Their licences and distribution rights have **not** been independently checked; the licence column below is only what the Hugging Face dataset card or API reported when the workspace was built (`documents/S0_S1_REPORT.md`, `data_manifests/DOWNLOAD_MANIFEST.json`). Treat it as unverified until someone confirms it. Share-alike or attribution terms (for example CC-BY-SA for Dolly) would apply to any redistribution.

## A. Research workspace benchmark (E1–E7, audits)

Source: Hugging Face datasets, at the revisions recorded in `data_manifests/DOWNLOAD_MANIFEST.json`, which also lists each downloaded file with its size and SHA-256 (use these to check a re-download).

| Dataset | HF revision (first 10) | Licence tag recorded | Files | Bytes |
|---|---|---|---|---|
| `deepset/prompt-injections` | `4f61ecb038` | apache-2.0 | 2 | 51,215 |
| `jackhhao/jailbreak-classification` | `2f2ceeb396` | apache-2.0 | 2 | 929,445 |
| `reshabhs/SPML_Chatbot_Prompt_Injection` | `02ce8084e9` | mit | 1 | 11,021,202 |
| `neuralchemy/Prompt-injection-dataset` | `7d70432dfc` | apache-2.0 | 6 | 2,171,470 |
| `JailbreakBench/JBB-Behaviors` | `886acc352a` | mit | 3 | 196,506 |
| `leolee99/NotInject` | `847ae76cf8` | mit | 3 | 35,051 |
| `Lakera/gandalf_ignore_instructions` | `04737b65e9` | mit | 3 | 51,515 |
| `databricks/databricks-dolly-15k` | `bdd27f4d94` | cc-by-sa-3.0 | 1 | 7,648,780 |
| `TrustAIRLab/in-the-wild-jailbreak-prompts` | `a10aab8eff` | mit | 4 | 18,353,633 |

Retrieval: download each dataset at the listed revision (the files are the Hugging Face parquet exports named `default__<split>__0.parquet` or similar in the manifest) into a workspace `data_raw/<owner>__<name>/` folder and compare each file's SHA-256 with the manifest. **The original download script was not found among the preserved scripts**, so the exact retrieval command is not documented here; `framework/build_benchmark.py` shows how the manifest and files are consumed. Hugging Face may require network access and, for some datasets, an access token.

Derived data not redistributed because it embeds the above text: `data/benchmark_v1.parquet`, `data/embeddings_minilm_l6_v2.npz`, the `*.parquet` score files under `runs/`, `quantum_advantage/PROMPT_EVALUATION_RESULTS.csv` (it has a `prompt` column that includes public-dataset prompts), `quantum_advantage/raw/`. They exist in the preserved original workspace (see `ORIGINAL_WORKSPACE.md`).

## B. Campaign and Phase 3 evaluation (in the repository's code)

`python -m scripts.qa.campaign.fetch_external` fetches, from the Hugging Face datasets-server at pinned revisions, `deepset/prompt-injections` (Apache-2.0), `jackhhao/jailbreak-classification` (Apache-2.0), `xTRam1/safe-guard-prompt-injection` (**no licence stated on its card**; used read-only for evaluation and never redistributed) and `Lakera/gandalf_ignore_instructions` (MIT). Files are cached under `artifacts/campaign_cache/` (git-ignored). The model bundles committed in this repository contain trained weights, not these datasets.

## C. What is redistributed because the project wrote it

Hand-authored or synthetic prompt sets: `classical_validation/unseen_test_dataset.json` (100 prompts), `quantum_advantage/corpus.csv` (510 rows, all marked `synthetic-authored`), `research/experiments/quantum_prompt_detection_50/PROMPT_DATASET_50.{json,csv}` (50 prompts). Their authorship is recorded in their own descriptions; no licence review beyond that has been done.
