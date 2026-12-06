# E7_PROVENANCE

Recorded 2026-12-05 ~22:15 (local) while E7 is running, **before any E7 result has been opened or analysed**. This is a factual record of what the relaunched E7 runs used; it does not amend the pre-registration.

- First attempt: run `20261205_191236_E7_qkernel_infam`, started 19:12, stopped by the user ~19:40, no results written (`ABORTED.txt`, `logs/e7_infam.log` kept). Not reused.
- Relaunch: `20261205_212101_E7_qkernel_infam` (within-family, 20 seeds, 14 workers) started 21:21; completed (meta.json present). `20261205_215849_E7_qkernel_lodo` (10 seeds) started automatically on its success; analysis (`framework/analyze_e7.py`) has not been run.
- Simulator gate `validate_qkernels.py`: max |K_numpy - K_pennylane| = 3.79e-15 (pennylane 0.45.1) on 2026-12-05.
- Embedding model: sentence-transformers/all-MiniLM-L6-v2, sentence_transformers 6.3.0, torch 2.15.0+cpu, max_seq_length 256, 26.2% of prompts truncated (see `data/embeddings_minilm_l6_v2.json`). The HF model revision hash was not recorded.

| file | mtime | sha256 |
|---|---|---|
| `research\E7_PREREGISTRATION.md` | 2026-12-05 18:25:50 | `0389d892029d77355e66e2567595d807ac584ca52e6cfb186008065c63484e88` |
| `framework\exp07_qkernel.py` | 2026-12-05 19:10:42 | `2a6305a2863fb7ab5abe886ad26ef7e6a84119e355c6f5885d2ab793a77d9142` |
| `framework\qkernels.py` | 2026-12-05 18:26:15 | `40bbf2971cfc75f79a1020e9cbfe33c014bf41c0378b9a61cb93e5cd66180d41` |
| `framework\validate_qkernels.py` | 2026-12-05 18:26:39 | `fd1dbf3fc0e985c62f2d00bf1ccbb72982901d8fc693c8aff15861d213b6a6dd` |
| `framework\analyze_e7.py` | 2026-12-05 19:13:15 | `8ea36fd6dce15b41034af1f18823e74bbe083f90acb8ec95a2de3e89c0e0d7bd` |
| `framework\tracker.py` | 2026-12-05 17:50:35 | `622eb2b8660eb4fefbb2329e002fc49ef16a6d4a8194ad89d16dbc39bee4fa3a` |
| `data\benchmark_v1.parquet` | 2026-12-05 17:49:20 | `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c` |
| `data\embeddings_minilm_l6_v2.npz` | 2026-12-05 19:10:10 | `3404800eb2ab1ccf5fea9c184c31444805a4e695a4ae04822a333337746ad383` |
| `data\embeddings_minilm_l6_v2.json` | 2026-12-05 19:10:11 | `f44c2b0ff4ca178538c84b63da68009f880859f7efff41580a98694a3350fff8` |
| `envs\requirements-research.lock.txt` | 2026-12-05 17:54:49 | `dca3d79a7165247e3109b32247f0e6eddce3cb0801cc40bb53b7e4d686bfd195` |

## Open pre-registration gaps raised by the internal review (INTERNAL_PEER_REVIEW.md item 10)
Unaddressed and **not amended**: no numeric geometric-difference criterion; no multiplicity control for the primary claim across about 30 cells; seed-level inference treats seeds as independent; no equivalence margin or power analysis; no length control; the Q-Guardian shipped quantum layer is not what E7 tests. Any amendment must be dated and added as a separate file **before** E7 results are unblinded, and requires the owner's decision.