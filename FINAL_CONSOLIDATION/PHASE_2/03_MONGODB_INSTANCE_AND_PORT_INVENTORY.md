# Phase 2 — Report 03: MongoDB Instance & Port Inventory

**Mode:** Read-only host inspection (`Get-NetTCPConnection`, process/service metadata, config file, read-only `pymongo`). No start/stop/reconfigure. No credential output.
**Evidence:** `mongodb_instances.csv`, live probe via `pymongo 4.20.2`.

---

## 1. Listener check (all project-relevant ports)

| Port | State | Owner |
|---|---|---|
| **27017** | **LISTEN** | PID 6488 `mongod` |
| 27117 | none | — |
| 27018 | none | — |
| 27019 | none | — |
| 27227 | none | — |
| 27230 | none | — |
| 27291 | none | — |
| 8000 | none | — |
| 8765 / 8767 / 8971 | none | — |

**Only one MongoDB listener exists: `127.0.0.1:27017`.** Port `27117` (the active `.env` target) has **no listener**.

## 2. Live instance

| Property | Value |
|---|---|
| Version | **MongoDB 9.0.8** |
| Bind | `127.0.0.1:27017` |
| Process | PID 6488; Windows service **`MongoDB`** (Auto / Running) |
| Binary | `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe --config ...\mongod.cfg` |
| dbPath | `D:\Program Files\MongoDB\Server\9.0\data` |
| Log | `D:\Program files\MongoDB\Server\9.0\log\mongod.log` |
| Storage engine | `wiredTiger` |
| Auth | **disabled** (`security:` block commented in config) |
| Reachability | Confirmed via read-only `pymongo` (`server_info` → 9.0.8) |

## 3. Port 27117 — status and conflicting documentation

- **Not listening now.** No process owns it.
- `.env` sets `MONGODB_URL=mongodb://localhost:27117` (the app would fail to connect as configured while only 27017 runs).
- Docs disagree on its role:
  - `FINAL_END_TO_END_INTEGRATION_VALIDATION.md` — Mongo "live DB" on **27117** (485 records, per that doc).
  - `PHASE4_DEPLOYMENT_READINESS.md` — API server `PORT=27117`.
  - `.env` — API `PORT=8000`, Mongo `27117`.
- The **27117-era data appears preserved** in `mongodb_backups/20261205_232658/q_guardian.json` (435 `analysis_history` docs; see Reports 04/08).
- **Directive:** treat `27117` as reserved/legacy; **do not repurpose, do not assume unique**. Reconcile the intended port with the owner before any Phase-3 migration.

## 4. Other data-bearing artifacts (not attached to any listener)

| Artifact | Port/Source | Status | Contents (from catalog strings) |
|---|---|---|---|
| `mongodb_data_27017/` (214 MB) | 27017 (name) | **Orphaned dir**, not attached to running mongod (running dbPath is elsewhere) | `_mdb_catalog.wt`: `admin.system.version`, `q_guardian.analysis_history`, `q_guardian.token_blocklist`; `analysis_history` .wt ≈ 966 KB |
| `test_mongodb_data/` (216 MB) | n/a | **Orphaned dir** | `q_guardian_test.{analysis_history,api_keys,users,token_blocklist}`; `analysis_history` .wt ≈ 1.16 MB |
| `mongodb_backups/20261205_232658/` | 27117-era export | JSON backup | `q_guardian.json` 4.79 MB (435 analysis_history), `q_guardian_test.json` (1 api_key) |
| `mongodb_backups/20261205_232659/` | persist-check export | JSON backup | `q_guardian_persist_check.json` (1 analysis_history, 1 user) |

Both orphaned dirs contain a `mongod.lock` and a 200 MB preallocated journal; doc counts are **unverified** because verifying them requires starting a mongod against them (forbidden under read-only rules).

## 5. Docker

- Docker **29.9.3 installed**, **daemon NOT running** (`npipe:////./pipe/dockerDesktopLinuxEngine` connect failure).
- No container inspection possible. Daemon was **not** started (read-only constraint). Recorded as a limitation, not a failure.

## 6. Findings for Phase 3 (do not act yet)

1. Only `27017` is live; `.env` points to dead `27117`.
2. The prior "live" dataset is recoverable from the JSON backup (435 docs) and possibly the orphaned WiredTiger dirs.
3. Auth is disabled — any migration must consider enabling auth or restricting to loopback explicitly.
4. 27117's dual meaning (Mongo vs API) is a documentation defect that must be resolved before deployment changes.
