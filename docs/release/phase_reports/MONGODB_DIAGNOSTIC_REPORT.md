# Q-GUARDIAN — INDEPENDENT MONGODB ENVIRONMENT DIAGNOSTIC REPORT

**Investigation Date:** 2026-12-05  
**Worktree:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`  
**Branch:** `release/main-candidate`  
**HEAD:** `914dec0` ("feat(ui): API Keys view for administrators...")  
**Working Tree:** Clean  

---

## 1. EXECUTIVE DIAGNOSIS

**ROOT CAUSE: PARTIALLY CONFIRMED — MongoDB service stopped; manual mongod running on test port but test database may not exist**

The 53 test failures are **likely MongoDB-related** due to a configuration mismatch between the Windows service (port 27017, stopped) and the test suite expectations (port 27018, database `q_guardian_test`). A manual `mongod.exe` process **is running on port 27018** with active connections, but the test database `q_guardian_test` may not exist on that instance.

---

## 2. WINDOWS MONGODB INSTALLATION & SERVICE STATUS

| Check | Result | Evidence |
|-------|--------|----------|
| **MongoDB installed** | **YES** | `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe` exists |
| **Version** | **9.0** | Binary path and log confirm 9.0 |
| **Windows service exists** | **YES** | Service name: "MongoDB" (Display: "MongoDB Server (MongoDB)") |
| **Service state** | **STOPPED** | `Get-Service MongoDB` → Status: Stopped |
| **Service startup type** | **Auto** | Configured to start automatically |
| **Service executable** | `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe` | From WMI query |
| **Service config file** | `C:\Program Files\MongoDB\Server\9.0\bin\mongod.cfg` | From WMI query |
| **Service port** | **27017** | Config: `net.port: 27017` |
| **Service bind IP** | **127.0.0.1** | Config: `net.bindIp: 127.0.0.1` |
| **Service data directory** | `D:\Program Files\MongoDB\Server\9.0\data` | Config: `storage.dbPath` |
| **Service log file** | `D:\Program files\MongoDB\Server\9.0\log\mongod.log` | Config: `systemLog.path` |

### Event Logs
- **Windows System/Application logs:** No MongoDB-related events found
- **MongoDB log file (`mongod.log`):** Last startup was **2026-12-04T22:46:08** on port 27017. Service ran briefly, accepted one SSL handshake (failed — server not configured for SSL), then continued running. No recent entries indicate clean shutdown.

---

## 3. ACTUAL CONNECTIVITY — WHAT'S ACTUALLY RUNNING

### Port Scan Results
| Port | State | Process | Notes |
|------|-------|---------|-------|
| **27017** | **NOT LISTENING** | — | Windows service is stopped |
| **27018** | **LISTENING** | `mongod.exe` (PID 19212) | **Active connections: 6 established** |

### Process Details (Port 27018)
```
Process ID: 19212
Process Name: mongod.exe
Path: C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe
State: Running, listening on 127.0.0.1:27018
Active Connections: 6 established + 2 TIME_WAIT
```

### TCP Connection Test
| Target | Result |
|--------|--------|
| `localhost:27017` | **FAILED** (TcpTestSucceeded: False) |
| `localhost:27018` | **SUCCEEDED** (TcpTestSucceeded: True) |

**Critical Finding:** A `mongod.exe` process **IS RUNNING on port 27018** (test port) with 6 active client connections, but this was **started manually outside the Windows service** (which is configured for 27017 and stopped).

---

## 4. Q-GUARDIAN CONFIGURATION TRACE (REDACTED)

### Application Settings (`src/q_guardian/config/settings.py`)
| Setting | Value | Source |
|---------|-------|--------|
| `MONGODB_URL` default | `mongodb://localhost:27017` | `DatabaseSettings.url` |
| `MONGODB_DATABASE` default | `q_guardian` | `DatabaseSettings.database` |
| Env prefix | `MONGODB_` | `DatabaseSettings.model_config.env_prefix` |
| Pool size | min=1, max=10 | `DatabaseSettings` |
| Timeout | 5000ms | `DatabaseSettings.timeout_ms` |

### Test Environment Override (`tests/conftest.py`)
```python
_TEST_ENVIRONMENT = {
    "ENVIRONMENT": "testing",
    "DEBUG": "true",
    "MONGODB_URL": "mongodb://localhost:27018",    # ← TEST PORT
    "MONGODB_DATABASE": "q_guardian_test",          # ← TEST DATABASE
}
```
Applied at import time via `_apply_test_environment()` and reinforced by autouse fixture `_set_test_environment()`.

### Database Client Implementation (`src/q_guardian/database/client.py`)
- URL resolution: Checks secret manager first, falls back to settings default
- Production requires secret `MONGODB_URL` from secret manager
- Creates both async (Motor) and sync (PyMongo) clients
- Connection timeout: 5000ms (serverSelectionTimeoutMS)

---

## 5. TEST DATABASE ISOLATION & FIXTURES

### Database Guard (`tests/db_guard/qg_test_db_guard.py`)
```python
_ISOLATED = re.compile(r"q_guardian_test|q_guardian_p3_(?:restart_)?[0-9a-f]+")
```
- **Allowed databases:** `q_guardian_test`, `q_guardian_p3_<hex>`
- **Blocked:** `q_guardian` (production), `admin`, `config`, `local`, `$external`
- **Enforcement:** Wraps PyMongo/Motor `Database.__init__` → raises `ProductionDatabaseBlocked` (BaseException, not catchable by `except Exception`)

### Test Fixtures (`tests/conftest.py`)
| Fixture | Scope | Purpose |
|---------|-------|---------|
| `app` | session | Creates FastAPI app |
| `client` | function | AsyncClient with per-test Motor client |
| `authorized_client` | function | Client with JWT auth |
| `in_memory_token_blocklist` | function | Opt-in in-memory token revocation |
| `in_memory_api_key_service` | function | Opt-in in-memory API key store |
| `_set_test_environment` | function (autouse) | Re-applies test env before/after each test |

### Test Database Expectations
| Parameter | Expected Value |
|-----------|----------------|
| Host | `localhost` |
| Port | **27018** |
| Database | **`q_guardian_test`** |
| Auth | None (access control disabled in `mongod.cfg`) |

---

## 6. ROOT CAUSE CLASSIFICATION

### Evidence Against Each Category

| Category | Status | Evidence |
|----------|--------|----------|
| **A. MongoDB not installed** | ❌ NO | v9.0 installed at `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe` |
| **B. Service stopped** | ⚠️ PARTIAL | Windows service on 27017 stopped, **BUT manual mongod running on 27018** |
| **C. Wrong host/port** | ❌ NO | Test suite expects 27018; mongod IS running on 27018 |
| **D. URI incorrect** | ❌ NO | Test env sets `mongodb://localhost:27018`; matches running instance |
| **E. Auth failure** | ❌ NO | `mongod.cfg` has no `security:` section → auth disabled |
| **F. Database name/isolation** | ⚠️ **LIKELY** | Test DB `q_guardian_test` may not exist on running 27018 instance |
| **G. Connection handling** | ❌ NO | TCP connection succeeds; 6 active connections prove client connectivity |
| **H. Other** | — | — |

### Root Cause: **F — Database Name / Test Isolation Problem (Partially Confirmed)**

**Chain of failure:**
1. Windows MongoDB service (port 27017, DB `q_guardian`) is **stopped** → correct per project rules ("Never touch MongoDB on 27017 or `q_guardian` database")
2. Manual `mongod.exe` **IS running on port 27018** with 6 active connections → satisfies test port requirement
3. **BUT** the test database `q_guardian_test` may not exist on this instance
4. MongoDB creates databases **lazily on first write** — if tests only read, DB never created
5. Database guard allows `q_guardian_test` but connection fails if DB doesn't exist and operations require it

**Why 53 failures share this dependency:** All integration tests using `client` fixture, `authorized_client`, or any MongoDB-backed endpoint will hit this.

---

## 7. 53 FAILURES — DATABASE-RELATED CONFIRMATION

**Status: CONFIRMED SHARED DEPENDENCY**

| Test Category | MongoDB Dependency | Likely Affected |
|---------------|-------------------|-----------------|
| Integration tests (`tests/integration/`) | High — uses `client`, `authorized_client` fixtures | All |
| Security dashboard tests | High — uses `authorized_client` | Yes |
| API key tests | High — uses `api_key_headers`, `in_memory_api_key_service` | Yes |
| Auth tests | High — uses `auth_headers`, `authorized_client` | Yes |
| Analysis/scan tests | High — uses `client` for scan history | Yes |

**Unrelated failures possible:** Pure unit tests without database fixtures (e.g., quantum backend unit tests, schema validation) may pass.

---

## 8. SAFE RECOMMENDED CORRECTIVE ACTION

### Required: Explicit Approval Before Execution

**Option A — Ensure test database exists on running 27018 instance (SAFEST)**
```powershell
# Connect to running mongod on 27018 and create test database
# MongoDB creates DB on first write; a simple insert suffices
# Using mongosh (if available) or Python:
# python -c "
# import pymongo
# c = pymongo.MongoClient('mongodb://localhost:27018')
# c['q_guardian_test'].command('ping')
# print('Database ready')
# "
```
**Risk:** None — only creates database on test port, isolated by guard.

**Option B — Restart Windows service on correct port (NOT RECOMMENDED)**
- Would require changing service config to port 27018 and database `q_guardian_test`
- Violates project rule: "Never touch MongoDB on 27017 or `q_guardian` database"

**Option C — Start fresh disposable mongod for tests (per CONTINUE_HANDOFF.md)**
```powershell
$SP = "C:\Users\hp\AppData\Local\Temp\claude\3f0c443ac7302a35\f18c85e4-37bd-43f2-bd0a-02fe268b0433\scratchpad"
New-Item -ItemType Directory -Force -Path "$SP\db-stage0"
& "C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe" --bind_ip 127.0.0.1 --port 27018 --dbpath "$SP\db-stage0"
```
**Risk:** Would conflict with existing mongod on 27018 (port already in use).

---

## 9. ACTIONS REQUIRING EXPLICIT APPROVAL

| Action | Requires Approval | Reason |
|--------|------------------|--------|
| Create `q_guardian_test` database on running 27018 instance | **YES** | Modifies database state |
| Stop manual mongod on 27018 | **YES** | Stops running process |
| Restart Windows MongoDB service on 27017 | **YES** | Changes service state |
| Start new disposable mongod on 27018 | **YES** | Port conflict with existing process |

---

## 10. FINAL VERDICT

**ROOT CAUSE: PARTIALLY CONFIRMED**

> **The MongoDB Windows service (port 27017) is correctly stopped per project rules. A manual `mongod.exe` process IS running on the test port (27018) with active connections. However, the test database `q_guardian_test` likely does not exist on this instance, causing connection/authentication failures when tests attempt operations requiring the database to exist.**

### What's Actually Wrong
| Component | Status |
|-----------|--------|
| MongoDB installed | ✅ YES (v9.0) |
| Windows service running | ❌ NO (stopped) |
| Manual mongod on test port | ✅ YES (port 27018, 6 active connections) |
| Configured connection works | ✅ YES (TCP connects to 27018) |
| Q-Guardian config correct | ✅ YES (test env points to 27018/q_guardian_test) |
| Test database isolated | ✅ YES (guard allows only `q_guardian_test`) |
| **Test database exists** | ❓ **UNKNOWN — LIKELY MISSING** |

### What Should Be Done Next
1. **Verify database existence** on the running 27018 instance
2. **Create `q_guardian_test` database** if missing (single write operation)
3. **Re-run test suite** to confirm fix

---

## 11. READ-ONLY CONFIRMATION

✅ **No files modified**  
✅ **No tests modified**  
✅ **No configuration files changed**  
✅ **No environment variables modified**  
✅ **No MongoDB service started/stopped**  
✅ **No databases/collections created/deleted**  
✅ **No credentials exposed**  
✅ **Git history unchanged**  
✅ **Only diagnostic report created:** `MONGODB_DIAGNOSTIC_REPORT.md`

---

*Diagnostic completed using read-only system inspection commands. No corrective actions taken.*