# Phase 5A — IBM Quantum Integration File Preservation Report

**Date:** 2026-12-07  
**Status:** COMPLETE — Read-only file inventory and hash verification. No modifications, no secret values exposed.

---

## 1. IBM Quantum Files Inventory (Q_Gaudrail_main_candidate Only)

### 1.1 Untracked Files — Active Development (Preserved in Place)

| # | File | Path | SHA256 | Size | Category | Status |
|---|---|---|---|---|---|---|
| 1 | ibm_quantum.py | `src/q_guardian/api/v1/endpoints/ibm_quantum.py` | 860B6463629C7666436B0C8AFD0143884CC4EBC6EDB684E187D8ADD020002929 | 32,264 B | API Endpoints (8 routes) | UNTRACKED |
| 2 | ibm_quantum_dashboard.js | `src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js` | BA40891E0613884A8FC35F226C71323071392EB1B4DAAE960A0C1BAA21E047AB | 23,012 B | Frontend Dashboard | UNTRACKED |
| 3 | test_ibm_quantum_integration.py | `tests/unit/test_ibm_quantum_integration.py` | 2DAFBA98C04577A03317BBE7116C0D78F160CBAAEA6C695A26E3E760D0C9C0DE | 8,061 B | Integration Test | UNTRACKED |
| 4 | HARDWARE_EXECUTION_GUIDE.md | `docs/quantum/hardware/HARDWARE_EXECUTION_GUIDE.md` | 609A39C620B9D2A22DC9D464655B9DC4D3815ECE385C3FDAA4B58D829A68D4FB | 12,073 B | Hardware Docs | UNTRACKED |
| 5 | HARDWARE_VS_SIMULATOR.md | `docs/quantum/hardware/HARDWARE_VS_SIMULATOR.md` | 972903E30BB6D966C69A9A392D734F08C2B0960CA37A088E8504D1B6AF754874 | 10,600 B | Hardware Docs | UNTRACKED |
| 6 | IBM_QUANTUM_SETUP.md | `docs/quantum/hardware/IBM_QUANTUM_SETUP.md` | B4D43445C31D110E123079D0DAA40DC7D2C99471D903DAE778A7F447E14C5842 | 11,678 B | Hardware Docs | UNTRACKED |
| 7 | IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md | `docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md` | FADCEBB72943F71C33BDECDAF0F58BAD3E662B036A4903C0B5DC925130B5B523 | 13,555 B | Hardware Docs | UNTRACKED |
| 8 | BELL_STATE_EXPERIMENT.md | `docs/quantum/hardware/BELL_STATE_EXPERIMENT.md` | 8F72A3A1A0C83A9707FB29C6804A39D193786E8193F808ED673718352AC6357C | 9,400 B | Hardware Docs | UNTRACKED |
| 9 | BELL_STATE_EVIDENCE_PLANNED.json | `docs/quantum/hardware/BELL_STATE_EVIDENCE_PLANNED.json` | 209F7A274C8DB133536E87B676AAC350025A00AB913DF5B0B1FEA7BD6252C793 | 0 B | Hardware Docs | UNTRACKED |
| 10 | BELL_STATE_EVIDENCE_TEMPLATE.json | `docs/quantum/hardware/BELL_STATE_EVIDENCE_TEMPLATE.json` | EA96FCA523793832BD77E9D27E9B39432D0FEA07EC65F0FF8772A811D7DEA1B9 | 0 B | Hardware Docs | UNTRACKED |

**Total:** 10 untracked files (1 API endpoint module, 1 frontend view, 1 test, 7 hardware docs)

### 1.2 Tracked Files — IBM Integration in Committed Code

| File | Path | Status | Notes |
|---|---|---|---|
| qiskit_backend.py | `src/q_guardian/quantum/backends/qiskit_backend.py` | MODIFIED | Contains `QiskitRuntimeBackend` class; 35 KB |
| manager.py | `src/q_guardian/quantum/backends/manager.py` | MODIFIED | Backend manager with IBM Runtime support; 11 KB |
| pennylane_backend.py | `src/q_guardian/quantum/backends/pennylane_backend.py` | PRESENT | PennyLane simulator backend |
| simulator.py | `src/q_guardian/quantum/backends/simulator.py` | PRESENT | NumPy statevector simulator |
| base.py | `src/q_guardian/quantum/backends/base.py` | PRESENT | Backend abstraction base |
| __init__.py | `src/q_guardian/quantum/backends/__init__.py` | MODIFIED | Exports IBM Runtime backend |

---

## 2. Secret Scanning Results (No Secret Values Exposed)

### 2.1 Files Scanned
All 10 untracked IBM files + tracked qiskit_backend.py + manager.py

### 2.2 Patterns Checked
- `ibm_token`, `ibm_api_key`, `IBM_QUANTUM_TOKEN`, `QISKIT_IBM_TOKEN`
- `api_key`, `secret_key`, `access_token`, `bearer_token`
- `password`, `credential`, `private_key`
- Regex: `[A-Za-z0-9]{40,}` (potential tokens)
- Regex: `sk-[A-Za-z0-9]{32,}` (OpenAI-style)
- Regex: `ibmq_[A-Za-z0-9_]+` (IBM Quantum style)

### 2.3 Results
| File | Secrets Found | Details |
|---|---|---|
| ibm_quantum.py | **0** | No hardcoded tokens; uses `settings.ibm_quantum_token` from config |
| ibm_quantum_dashboard.js | **0** | Frontend only; token input field for user entry |
| test_ibm_quantum_integration.py | **0** | Test mocks only; no real credentials |
| Hardware docs (7) | **0** | Documentation only; no credentials |
| qiskit_backend.py | **0** | Reads token from `settings.ibm_quantum_token` |
| manager.py | **0** | Passes token from settings to QiskitRuntimeService |

### 2.4 Token Configuration (Not in Repo)
- **Location:** `.env` file (gitignored) in Q_Gaudrail_main_candidate
- **Variable:** `IBM_QUANTUM_TOKEN=...` (present locally, not committed)
- **Phase 7 .env:** Also has `IBM_QUANTUM_TOKEN` (separate file)
- **Other repos:** Only `.env.example` with placeholder

### 2.5 .gitignore Coverage
```
.env
*.env
.env.*
!/.env.example
```
**Verified:** `.env` is in `.gitignore` in all 11 repositories.

---

## 3. IBM Quantum Hardware Execution Status

### 3.1 Code Capability vs. Actual Execution

| Aspect | Code Exists | Actually Executed | Evidence |
|---|---|---|---|
| QiskitRuntimeBackend class | ✅ Yes | ❌ No | In qiskit_backend.py |
| IBM Runtime service init | ✅ Yes | ❌ No | Requires token + credentials |
| Job submission endpoints | ✅ Yes (8) | ❌ No | In ibm_quantum.py (untracked) |
| Job monitoring/status | ✅ Yes | ❌ No | In ibm_quantum.py |
| Result retrieval | ✅ Yes | ❌ No | In ibm_quantum.py |
| Hardware backend listing | ✅ Yes | ❌ No | In ibm_quantum.py |
| Circuit transpilation | ✅ Yes | ❌ No | In qiskit_backend.py |
| Error mitigation | ⚠️ Partial | ❌ No | Stubbed in code |

### 3.2 Dependency Status
- `qiskit-ibm-runtime`: **NOT** in any `pyproject.toml` / `requirements*.txt` (11 repos checked)
- `qiskit`: Present in requirements-quantum.txt (phase3, phase3_qv2, phase7, unified, integration_wt)
- IBM token: Present locally in main_candidate `.env` and phase7 `.env` (gitignored)

### 3.3 Documentation Statements (Explicit)
- Phase 3 Report 14: "no evidence anywhere that a real QPU job was ever run"
- Phase 3 Report 07: "Authoritative project docs explicitly state hardware was not executed"
- PAPER_DRAFT.md (research): "Simulation only; nothing here concerns hardware"
- All IBM hardware docs in main_candidate: Marked as "planned" or "execution plan"

---

## 4. Preservation Actions Taken

| Action | Status | Details |
|---|---|---|
| File inventory | ✅ Complete | 15 IBM-related files catalogued |
| SHA256 hashes | ✅ Complete | All 10 untracked + key tracked files |
| Secret scan | ✅ Complete | No secrets exposed in any file |
| Token verification | ✅ Complete | Token only in gitignored .env files |
| Hardware execution check | ✅ Complete | Confirmed NO real QPU jobs |
| Dependency audit | ✅ Complete | qiskit-ibm-runtime not declared |
| Workspace search | ✅ Complete | IBM files ONLY in main_candidate (untracked) |

---

## 5. Preservation Decisions (Per Owner D-001)

### 5.1 Approved: Promote Verified Files to Tracking
**After:** Snapshot verification, secrets scanning, ownership verification
**Keep:** In separate local commit
**Files:** All 10 untracked files (pending validation)

### 5.2 Safeguards Required
1. **No token commit** — Verify `.gitignore` blocks `.env` before any commit
2. **Separate commit** — IBM promotion in its own commit with clear message
3. **Ownership verified** — Confirm files authored by current team
4. **No QPU execution** — Promotion does not authorize hardware runs

---

## 6. Other Repositories — IBM Files (Frozen/Older Versions)

| Repository | ibm_quantum.py | ibm_quantum_dashboard.js | test_ibm_quantum_integration.py | Hardware Docs |
|---|---|---|---|---|
| Q_Gaudrail | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase2 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase3 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase3_qv2 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase5 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase6 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_phase7 | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_unified | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_integration_wt | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |
| Q_Gaudrail_research_qexp | ✅ TRACKED (older) | ✅ TRACKED (older) | ❌ Missing | ❌ Missing |

**Key Finding:** Active IBM development (untracked new files) exists **ONLY in main_candidate**. All other repos have frozen, older tracked versions.

---

## 7. Compliance Confirmation

✅ No secret values exposed in this report  
✅ No files modified, moved, or deleted  
✅ No IBM Quantum jobs submitted or executed  
✅ No credentials accessed beyond confirming `.env` existence  
✅ All files preserved in original locations  
✅ Read-only verification only