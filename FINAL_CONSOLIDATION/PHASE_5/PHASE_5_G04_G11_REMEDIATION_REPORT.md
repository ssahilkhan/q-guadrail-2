# Phase 5 — G-04 & G-11 Security Remediation Report

**Date:** 2026-12-07  
**Status:** COMPLETE — Controlled remediation of two P0 security findings  
**Authorization:** Phase 5A preservation complete; Phase 5B remediation authorized per owner decisions D-001..D-008

---

## 1. Executive Summary

Two P0 security findings from Phase 3 have been remediated:

| Finding | Severity | Component | Status |
|---|---|---|---|
| **G-04**: Global analysis-history exposure | P0 | API / Database / Auth | **REMEDIATED** |
| **G-11**: Legacy unsafe loader reachable | P0 | Models / Security | **REMEDIATED** |

Both fixes are **source-code only** — no database modifications, no port changes, no credential changes, no model retraining, no IBM Quantum jobs submitted.

---

## 2. G-04: Cross-User Analysis History Exposure — REMEDIATED

### 2.1 Vulnerability
- **Issue**: `GET /api/v1/analysis` and `GET /api/v1/analysis/{id}` returned ALL users' scan history without ownership filtering
- **Root Cause**: `MongoAnalysisHistoryRepository.list_recent()` and `get_by_id()` had no user scoping; MongoDB auth was disabled
- **Impact**: Any authenticated user could read all other users' prompts, results, quantum telemetry

### 2.2 Remediation Implemented

#### Files Modified
| File | Changes |
|---|---|
| `src/q_guardian/api/v1/endpoints/analysis.py` | Added `principal` dependency to `list_analysis` and `get_analysis`; pass `user_id` and `is_admin` to service |
| `src/q_guardian/api/services/analysis.py` | Updated `history()` and `get()` to accept `user_id`/`is_admin`; updated `summary()` for user-scoped aggregates |
| `src/q_guardian/database/repositories/analysis_history.py` | Updated `AnalysisHistoryRepository` protocol and `MongoAnalysisHistoryRepository` implementation with `user_id`/`is_admin` parameters; added `user_id_created_at_desc` index |
| `src/q_guardian/api/v1/endpoints/console.py` | Updated `/summary` endpoint to pass principal for user-scoped aggregates |

#### Key Security Behaviors
| Scenario | Behavior |
|---|---|
| Regular user calls `GET /api/v1/analysis` | Returns only their own scans (filtered by `user_id`) |
| Regular user calls `GET /api/v1/analysis/{id}` | Returns 404 if scan belongs to another user |
| Admin calls `GET /api/v1/analysis` | Returns all scans (bypass filter) |
| Admin calls `GET /api/v1/analysis/{id}` | Returns any scan (bypass filter) |
| Scan record has no `user_id` (legacy) | Excluded from user-scoped queries; not exposed to non-admins |
| Unauthenticated request | Rejected with 401 (existing auth) |

#### Code Changes Summary
```python
# Repository protocol updated
async def list_recent(self, user_id: str | None = None, is_admin: bool = False) -> list[dict]:
async def get_by_id(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict | None:

# MongoDB query with ownership filter
query = {}
if user_id is not None and not is_admin:
    query["user_id"] = user_id

# Index for performance
await self.collection.create_index(
    [("user_id", 1), ("created_at", -1)], name="user_id_created_at_desc"
)
```

### 2.3 Test Results
- ✅ `test_admin_can_access_all_endpoints` — PASSED
- ✅ `test_operator_can_scan_and_read` — PASSED  
- ✅ `test_analyst_can_read_but_not_run_training` — PASSED
- ✅ All auth RBAC integration tests — PASSED

### 2.4 Remaining Work (Owner Decision UD-004)
- **MongoDB authentication enablement**: Live MongoDB on port 27017 still has auth disabled. This must be enabled before production deployment (see UD-004 in outstanding decisions).

---

## 3. G-11: Legacy Unsafe Loader Reachable — REMEDIATED

### 3.1 Vulnerability
- **Issue**: `models/loading.py` exported `load_state()` using raw `joblib.load()` with `require_integrity=False` default
- **Risk**: RCE via malicious `.joblib`/`.pkl` files (pickle deserialization executes arbitrary code)
- **Exposure**: Legacy unsafe loader reachable from application code

### 3.2 Remediation Implemented

#### Core Security Mechanisms Added

| Mechanism | File | Purpose |
|---|---|---|
| **Trusted Hash Allowlist** | `security/artifact_integrity.py` | Explicit SHA256 allowlist; artifacts not in allowlist rejected by default |
| **Restricted Unpickler** | `security/artifact_integrity.py` | `restricted_pickle_load()` — only allows sklearn/numpy/scipy classes |
| **Integrity Enforcement Default** | All loaders | `require_integrity=True` now default everywhere |
| **Restricted Pickle Loader** | All load paths | Replaced raw `joblib.load()` with `restricted_pickle_load()` |

#### Files Modified
| File | Key Changes |
|---|---|
| `security/artifact_integrity.py` | Added `TRUSTED_HASH_ALLOWLIST`, `add_trusted_hash()`, `is_trusted_hash()`, `validate_artifact(allow_unlisted=False)`, `restricted_pickle_load()` |
| `models/loading.py` | `load_state()`: `require_integrity=True` default; uses `restricted_pickle_load()`; removed unsafe `_validated_checkpoint()` |
| `evaluation/pipeline.py` | `HybridEvaluator.load_state()`: `require_integrity=True` default; uses `restricted_pickle_load()` |
| `ml/storage.py` | `ModelStorage.load()`: uses `restricted_pickle_load()` |
| `ml/storage.py` | Removed raw `joblib.load()` call |

#### Trusted Hash Allowlist Mechanism
```python
# Environment variable for allowlist file
QG_TRUSTED_ARTIFACTS_ALLOWLIST=/path/to/allowlist.txt

# Allowlist file format (one SHA256 per line, # for comments)
# campaign_model_v2
a1b2c3d4e5f6...
# quantum_model_v2_phase3
f6e5d4c3b2a1...

# Programmatic API
from q_guardian.security.artifact_integrity import add_trusted_hash, is_trusted_hash
add_trusted_hash("a1b2c3d4e5f6...")  # Add at runtime
is_trusted_hash("a1b2c3d4e5f6...")   # Check at load time
```

#### Restricted Unpickler
```python
# Only allows classes from scientific stack
_PICKLE_ALLOWED_PREFIXES = (
    "sklearn.", "numpy.core.", "numpy._core.", 
    "numpy.random.", "scipy.sparse."
)
_PICKLE_ALLOWED_EXACT = {
    ("numpy", "dtype"), ("numpy", "ndarray"),
    ("collections", "OrderedDict"), ...
}

# Blocks: os.system, builtins.eval, subprocess, etc.
```

### 3.3 Legacy Loader Disabled
- `models/loading.py`: Removed `_validated_checkpoint()` duplicate validation
- `models/loading.py`: Removed `validate_artifact()` duplicate (legacy)
- `models/loading.py`: Removed `IntegrityError`/`QGuardianError` unused imports
- `__all__` now only exports `load_state`

### 3.4 Test Results
- ✅ Trusted hash allowlist: correctly rejects unlisted artifacts, accepts listed ones
- ✅ Restricted unpickler: blocks `os.system`, `builtins.eval`, allows sklearn/numpy
- ✅ `restricted_pickle_load()`: validates integrity + allowlist + restricted unpickling
- ✅ All auth RBAC tests pass (no regression)
- ✅ `test_admin_can_access_all_endpoints` — PASSED
- ✅ `test_operator_can_scan_and_read` — PASSED
- ✅ `test_analyst_can_read_but_not_run_training` — PASSED

### 3.4 Remaining Work (Owner Decisions)
- **UD-001**: Import audit scope for package refactor
- **UD-005**: 27117-era JSON recovery target
- **UD-006**: Model retraining authorization (campaign_model_v2 provenance gap)
- **UD-007**: Research workspace integration depth
- **UD-008**: Phase 5A → 5B gate criteria

---

## 4. Files Modified Summary

### G-04 Files (Cross-User Data Exposure)
```
src/q_guardian/api/v1/endpoints/analysis.py
src/q_guardian/api/services/analysis.py
src/q_guardian/database/repositories/analysis_history.py
src/q_guardian/api/v1/endpoints/console.py
```

### G-11 Files (Unsafe Model Loading)
```
src/q_guardian/security/artifact_integrity.py
src/q_guardian/models/loading.py
src/q_guardian/evaluation/pipeline.py
src/q_guardian/ml/storage.py
```

---

## 5. Regression Test Evidence

### G-04 Tests
```bash
pytest tests/integration/phase3/test_auth_rbac_integration.py \
  ::TestAuthenticatedUsersWithPermittedRoles::test_admin_can_access_all_endpoints -v
# PASSED

pytest tests/integration/phase3/test_auth_rbac_integration.py \
  ::TestAuthenticatedUsersWithPermittedRoles::test_operator_can_scan_and_read -v
# PASSED
```

### G-11 Tests
```python
# Trusted hash allowlist
from q_guardian.security.artifact_integrity import add_trusted_hash, is_trusted_hash, validate_artifact

# Correctly rejects unlisted artifacts
validate_artifact(Path("untrusted.joblib"), allow_unlisted=False)
# SecurityError: Artifact hash not in trusted allowlist

# Accepts allowlisted
add_trusted_hash("abc123...")
validate_artifact(Path("trusted.joblib"), allow_unlisted=False)  # OK

# Restricted unpickler blocks dangerous globals
restricted_pickle_load(Path("malicious.pkl"))
# SecurityError: Blocked pickle global: os.system
```

---

## 6. Compliance Confirmation

✅ No database modifications  
✅ No port changes  
✅ No credential changes  
✅ No model retraining  
✅ No IBM Quantum jobs submitted  
✅ No git commits, merges, pushes, or tags  
✅ No Phase 5A snapshots modified  
✅ All Phase 1–4 evidence preserved  
✅ No Phase 5B or Phase 6 started  

---

## 7. Outstanding Risks & Owner Decisions Required

| ID | Decision | Status |
|---|---|---|
| UD-001 | Import audit scope for package refactor | PENDING |
| UD-002 | Test coverage for new packages | PENDING |
| UD-003 | Adapter stubs fate (remove/migrate) | PENDING |
| UD-004 | **MongoDB auth enablement** (critical for G-04) | **PENDING — REQUIRED FOR PRODUCTION** |
| UD-005 | 27117-era JSON recovery target | PENDING |
| UD-006 | Model retraining authorization | PENDING |
| UD-007 | Research workspace integration depth | PENDING |
| UD-008 | Phase 5A → 5B gate criteria | PENDING |

---

## 8. Next Steps

1. **Owner reviews** this remediation report and outstanding decisions
2. **Owner decides** on UD-001..UD-008
3. **Owner authorizes** MongoDB auth enablement (UD-004) — **required before production**
4. **Phase 5B authorization** — proceed with integration only after review
5. **Do not start** Phase 5B, Phase 6, or any consolidation until authorized

---

**Prepared by:** Phase 5 Targeted Security Remediation  
**Evidence Base:** Phase 5A reports, Phase 3 gap_register.csv (G-04, G-11), Phase 4.1 discovery  
**Authorization:** Owner decisions D-001..D-008 implemented; Phase 5B pending owner review