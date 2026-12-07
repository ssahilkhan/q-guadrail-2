# Phase 2 — Report 02: Database & Data Reference Discovery

**Scope:** Text/config/code references to MongoDB, datasets, and data paths inside `Q_Gaudrail_main_candidate`
**Mode:** Read-only scan (no host contacted except the local live mongod; no secrets printed)
**Evidence:** scan of 1,636 text files (≤1 MB, excluding `.git/.venv/venv/site-packages/node_modules/dist/build/__pycache__`), 5,635 matches across 455 unique files.

---

## 1. Reference counts by kind

| Kind | Matches |
|---|---:|
| `dataset` (dataset names/ids) | **4,812** |
| `collection` (collection references) | **407** |
| `mongo_uri` (`mongodb://` URIs) | **140** |
| `mongo_env` (`MONGODB_*` env vars) | **119** |
| `port_27017` | **74** |
| `port_27117` | **61** |
| `mongo_client` (client construction) | **22** |

## 2. Configuration truth (sanitized)

From `.env` / `.env.example` (credentials, secrets, tokens redacted; not printed):

| Key | `.env` (active) | `.env.example` (template) |
|---|---|---|
| `MONGODB_URL` | `mongodb://localhost:27117` (no credentials) | `mongodb://localhost:27017` (no credentials) |
| `MONGODB_DATABASE` | `q_guardian` | `q_guardian` |
| `MONGODB_MIN/MAX_POOL_SIZE` | 1 / 10 | 1 / 10 |
| `HOST` / `PORT` (app) | `0.0.0.0` / `8000` | `0.0.0.0` / `8000` |
| `MONGODB_HISTORY_COLLECTION` / `MONGODB_USER_COLLECTION` | set | set |
| `SECRET_KEY`, `AUTH_USERS`, `API_KEY_HEADER`, `IBM_QUANTUM_TOKEN` | present (redacted) | — |

**Key discrepancy:** the **active `.env` targets port `27117`**, while the only running MongoDB listens on **`27017`** (see Report 03). The example/template targets `27017`. This is the origin of the "27117 is in use in this project context" statement — it is the *configured* DB port, not a currently listening socket.

### Documentation inconsistency on 27117/8000
- `docs/release/FINAL_END_TO_END_INTEGRATION_VALIDATION.md`: "live app (8000) and live MongoDB (27117)" — treats **27117 as MongoDB**.
- `docs/release/phase_reports/PHASE4_DEPLOYMENT_READINESS.md`: `PORT=27117` / `QG_PORT` as the **API server** port.
- `.env`: app `PORT=8000`, Mongo `27117`.
- **Resolution for Phase 3:** treat 27117 as *reserved/legacy*. Do not repurpose it. Confirm intended Mongo port with owner before any migration.

## 3. Ports referenced

| Port | Role (docs/config) | Currently listening |
|---|---|---|
| 27017 | Mongo default; `.env.example`; live server | **YES** (`mongod` 9.0.8, PID 6488) |
| 27117 | `.env` Mongo URL; "live DB" in E2E doc; also Phase-4 API port | **NO** |
| 8000 | App/uvicorn (`PORT`) | NO |
| 27018 / 27230 / 27291 | Throwaway/integration-test Mongo instances (E2E doc) | NO |
| 27117 (again) | Phase-4 deployment readiness `QG_PORT` | NO |

## 4. Dataset references (dominant signal)

Dataset identifiers dominate references (4,812). Recurring datasets:

- **deepset/prompt-injections** — canonical in-domain training set (662 rows; also mirrored at `data/prompt_injections.jsonl`).
- **jackhhao/jailbreak-classification** — 1,306 rows (train 1,044 + test 262) in `artifacts/campaign_cache/`.
- **databricks-dolly** (benign cap 2,000), **gandalf**, **notinject**, **spml**, **trustair** — benchmark_v1 composition.
- **JailbreakBench/JBB-Behaviors** (200), **WildJailbreak**, **HarmBench**, **AdvBench**, **JailBreakV**, **HEX-PHI**, **PAL**, **AgentDojo**, **CyberSecEval** — external/robustness sets.
- Cached HF artifacts: `artifacts/campaign_cache/deepset__prompt-injections.{train,test}.json` (546/116), `jackhhao__jailbreak-classification.{train,test}.json` (1,044/262).

## 5. Collection references (code-level)

Referenced collections across code/tests: `analysis_history`, `users`, `api_keys`, `token_blocklist`, plus test-only `test_smoke_connection`. Index definitions referenced: `created_at_desc` (`created_at:-1,_id:-1`), `key_hash_unique`, `key_id_unique`, `expires_at_ttl` (TTL), `username_unique`. These match the live schema (Report 04).

## 6. Data directories found on disk

| Dir | Files | Bytes | Nature |
|---|---:|---:|---|
| `artifacts/` | 136 | 59.8 MB | models, splits, campaign cache, datasets |
| `experiments/training_diversity/` | — | ~37 MB | raw + assembled training arms |
| `research/` | 418 | 35.7 MB | experiment outputs, manifests, hold-outs |
| `data/` | 2 | 104 KB | `benchmark_prompts.jsonl` (62), `prompt_injections.jsonl` (662) |
| `mongodb_backups/` | 3 | 4.8 MB | JSON DB exports (27117-era) |
| `test_mongodb_data/` | 37 | 216 MB | **orphaned WiredTiger dir** (`q_guardian_test`) |
| `mongodb_data_27017/` | 52 | 214 MB | **orphaned WiredTiger dir** (`q_guardian`) |
| `logs/` | 2 | 11.4 MB | runtime logs (not parsed in Phase 2) |

## 7. Limitations

- Scan excluded binaries and files >1 MB; 8 large text candidates were skipped (count only).
- Docker daemon not running; container/volume references could not be verified.
- No external host contacted; only `127.0.0.1:27017` probed read-only.
- Secrets were parsed only to confirm presence; values never emitted.
