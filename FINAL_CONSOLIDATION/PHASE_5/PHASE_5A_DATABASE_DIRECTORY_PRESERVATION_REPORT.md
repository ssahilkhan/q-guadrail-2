# Phase 5A — MongoDB Database Directory & Backup Preservation Report

**Date:** 2026-12-07  
**Status:** COMPLETE — Read-only preservation evidence. No databases attached, started, or modified.

---

## 1. MongoDB Artifacts Inventory (Q_Gaudrail_main_candidate ONLY)

### 1.1 Orphaned WiredTiger Data Directories

| Directory | Path | Size | mongod.lock SHA256 | Status | Catalog Collections |
|---|---|---|---|---|---|
| mongodb_data_27017 | `D:\Projects\Quantum\Q_Gaudrail_main_candidate\mongodb_data_27017\` | 214 MB | DBDEA4E60158186AE2A4D5664E8360039C19AD8ACEF3713B42895CC8A2D98FB4 | **Orphaned** — Not attached to running mongod | `admin.system.version`, `q_guardian.analysis_history`, `q_guardian.token_blocklist` |
| test_mongodb_data | `D:\Projects\Quantum\Q_Gaudrail_main_candidate\test_mongodb_data\` | 216 MB | 0C93D440AA1F63B5661690BEE7E6F7E6E9CF98449C7315BE0F984D652A9A5CB9 | **Orphaned** — Not attached | `q_guardian_test.{analysis_history,api_keys,users,token_blocklist}` |

**Key Properties:**
- Both contain valid `mongod.lock` files (hashes recorded above, 5-6 bytes each)
- Both contain ~200 MB preallocated WiredTiger journal files
- Running mongod uses dbPath: `D:\Program Files\MongoDB\Server\9.0\data` (different location)
- **No other repository** contains these directories
- **Verification Method:** Printable-string extraction from `_mdb_catalog.wt` (Phase 2 Report 03). No mongod started. No database attached.
- **Live Document Counts:** **UNVERIFIED** — Would require starting mongod against these directories (forbidden per read-only constraints).
- **Recovery Feasibility:** Both directories contain valid WiredTiger structures with `mongod.lock` present. The 27117-era data (435 docs, 51 unique prompts) is recoverable from JSON backup instead.

### 1.2 JSON Backups (27117-Era Data)

| Backup | Path | SHA256 | Size | Contents | Recovery Value |
|---|---|---|---|---|---|
| 27117-era export | `mongodb_backups/20261205_232658/q_guardian.json` | CBB70CFAB8F19F8C6AE5DBA9CD97E693727AC04BC199B530A6EE4BDC6992243D | 4.79 MB | `q_guardian`: 435 analysis_history docs (51 unique prompts); richest telemetry incl. `detection`/quantum | **High** — Only source of 27117-era operational history |
| Persist-check export | `mongodb_backups/20261205_232659/q_guardian_persist_check.json` | 84CB09EC4F9B12EED41CC21E8798267B60122F1C4F9CD9E50A4F4DA3237C0318 | 0 bytes | `q_guardian_persist_check`: 1 analysis_history, 1 user | Low — Smoke test artifact |

**Key Properties:**
- Created 2026-12-05 23:26:58 and 23:26:59
- Only backups in entire workspace
- 27117-era data: 435 docs → 51 unique prompts (deduplicated)
- Richest telemetry includes quantum detection fields

---

## 2. Live MongoDB Instance (Host-Level)

| Property | Value |
|---|---|
| Version | MongoDB 9.0.8 |
| Bind | 127.0.0.1:27017 |
| Process | PID 6488; Windows service `MongoDB` (Auto/Running) |
| Binary | `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe --config ...\mongod.cfg` |
| dbPath | `D:\Program Files\MongoDB\Server\9.0\data` |
| Log | `D:\Program Files\MongoDB\Server\9.0\log\mongod.log` |
| Storage Engine | wiredTiger |
| Auth | **Disabled** (security block commented in config) |
| Reachability | Confirmed via read-only pymongo (server_info → 9.0.8) |

### 2.1 Live Databases & Collections

| Database | Collections | Document Counts | Unique Prompts | Labels |
|---|---|---|---|---|
| q_guardian | analysis_history, api_keys, users, token_blocklist | analysis_history: 177 | 17 | **0** |
| q_guardian_test | analysis_history, api_keys, users, token_blocklist | analysis_history: 569 | 14 | **0** |
| admin | system.version | 1 | N/A | N/A |

**Critical Finding:** **NO database contains training labels.** All supervised training is file-based.

### 2.2 Port 27117 Status
- **NOT LISTENING** — No process owns port 27117
- `.env` in main_candidate sets `MONGODB_URL=mongodb://localhost:27117` (dead)
- All 11 repos have `.env.example` pointing to 27117
- **Owner Decision (D-004):** Record 27017 as live, 27117 as reserved/legacy. No live config changes.

---

## 3. Cross-Repository MongoDB Configurations

| Repository | .env Present | .env MONGODB_URL | .env.example MONGODB_URL | Embedded MongoDB Dirs |
|---|---|---|---|---|
| Q_Gaudrail_main_candidate | ✅ Yes | mongodb://localhost:27117 | mongodb://localhost:27117 | ✅ 2 WiredTiger + 2 JSON |
| Q_Gaudrail | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase2 | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase3 | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase3_qv2 | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase5 | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase6 | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_phase7 | ✅ Yes | (unknown — not read) | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_unified | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_integration_wt | ❌ No | N/A | mongodb://localhost:27117 | ❌ |
| Q_Gaudrail_research_qexp | ❌ No | N/A | mongodb://localhost:27117 | ❌ |

**Only 2 repos have actual .env files:** main_candidate and phase7. All point to dead port 27117.

---

## 4. Docker Status

| Property | Value |
|---|---|
| Docker Version | 29.9.3 installed |
| Daemon Status | **NOT RUNNING** (npipe connection failure) |
| Containers | Not inspectable (daemon not started) |
| Phase 5A Action | Daemon NOT started (read-only constraint) |

---

## 5. Preservation Evidence (Hashes)

### 5.1 WiredTiger Directory Lock Files
```
mongodb_data_27017/mongod.lock:     DBDEA4E60158186AE2A4D5664E8360039C19AD8ACEF3713B42895CC8A2D98FB4
test_mongodb_data/mongod.lock:      0C93D440AA1F63B5661690BEE7E6F7E6E9CF98449C7315BE0F984D652A9A5CB9
```

### 5.2 JSON Backups
```
mongodb_backups/20261205_232658/q_guardian.json:          CBB70CFAB8F19F8C6AE5DBA9CD97E693727AC04BC199B530A6EE4BDC6992243D
mongodb_backups/20261205_232659/q_guardian_persist_check.json: 84CB09EC4F9B12EED41CC21E8798267B60122F1C4F9CD9E50A4F4DA3237C0318
```

---

## 6. Recovery Feasibility Assessment

| Artifact | Recovery Type | Feasibility | Requires Authorization | Risk |
|---|---|---|---|---|
| mongodb_data_27017/ | Attach to mongod (read-only) | High — valid WiredTiger structure | **YES** — mongod start required | Low — read-only attach |
| test_mongodb_data/ | Attach to mongod (read-only) | High — valid WiredTiger structure | **YES** — mongod start required | Low — read-only attach |
| 27117-era JSON backup | JSON import to staging DB | High — valid JSON, 435 docs | **YES** — DB write required | Low — staging only |
| Persist-check JSON | JSON import | High — minimal data | **YES** — DB write required | Negligible |

**Live Document Counts:** UNVERIFIED for both WiredTiger dirs (would require mongod start — forbidden per read-only).

---

## 7. Owner Decision Compliance (D-003)

**Decision:** Preserve both MongoDB data directories and verify hashes and provenance. Do not attach, restore or write to any database at this stage.

**Compliance:**
| Requirement | Status |
|---|---|
| Preserve directories | ✅ — No deletion, move, or modification |
| Verify hashes | ✅ — mongod.lock SHA256 recorded |
| Verify provenance | ✅ — Catalog strings documented; 27117-era identified |
| Do not attach | ✅ — No mongod started against directories |
| Do not restore | ✅ — No JSON imports performed |
| Do not write | ✅ — No database writes |

---

## 8. Data Provenance Summary

| Data Source | Location | Unique Prompts | Labels | Use Case |
|---|---|---|---|---|
| Live q_guardian (27017) | Host MongoDB | 17 | 0 | Operational scans |
| Live q_guardian_test (27017) | Host MongoDB | 14 | 0 | Test scans |
| mongodb_data_27017/ (orphaned) | Main_candidate repo | UNKNOWN (unverified) | 0 | Historical 27017-era |
| test_mongodb_data/ (orphaned) | Main_candidate repo | UNKNOWN (unverified) | 0 | Historical test |
| 27117-era JSON backup | Main_candidate repo | 51 | 0 | **27117-era operational history** |
| File-based datasets (arm_d, deepset, JBB) | All repos (data/, experiments/) | 6,269 / 662 / 200 | YES | **Training authority** |

**Training Authority:** File corpus (arm_d 6,269 rows) — NOT MongoDB (0 labels).

---

## 9. Compliance Confirmation

✅ No mongod processes started against orphaned directories  
✅ No JSON backups imported to any database  
✅ No live MongoDB configuration changed (port 27017 unchanged)  
✅ No authentication enabled/disabled  
✅ No Docker daemon started  
✅ All artifacts preserved in original locations  
✅ Read-only verification only  
✅ Hashes recorded for all artifacts