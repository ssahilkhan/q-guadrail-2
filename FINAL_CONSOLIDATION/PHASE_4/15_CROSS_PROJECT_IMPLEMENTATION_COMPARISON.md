# 15 — Cross-Project Implementation Comparison

Status: Phase 4 evidence report. Read-only. Data: `cross_project_feature_comparison.csv`, `main_candidate_missing_implementation_matrix.csv`, `implementation_conflict_matrix.csv`.

Method: compared key files across main_candidate, phase2, phase3_qv2, phase5, phase7, unified, and the auth worktree using byte size + MD5 (bounded hashing) and direct reads. Sizes are bytes; identical-hash files noted where relevant.

---

## 15.1 Component comparison matrix (VERIFIED)

| Feature | main_candidate | phase2 | phase3_qv2 | phase5 | phase7 | unified | auth | Best |
|---|---|---|---|---|---|---|---|---|
| api factory | 10,129 | 9,238 | 10,129 | 8,407 | 10,129 | 10,129 | 9,138 | main |
| v1 router | 3,076 | 2,852 | 2,972 | 2,997 | 2,972 | 2,972 | 2,852 | main |
| IBM endpoints | present | — | — | — | — | — | — | main-only |
| qiskit backend | 35,246 | 14,303 | 25,259 | 10,225 | 16,632 | 25,259 | 21,951 | main |
| backend manager | 10,599 | 8,416 | 9,216 | 8,277 | 9,112 | 9,112 | 8,869 | main |
| qsvm | 26,121 | 15,394 | 26,121 | 14,354 | 23,228 | 23,228 | 22,651 | main |
| vqc | 31,157 | — | 31,157 | — | 31,447 | 31,447 | 30,637 | phase7 (slightly larger) |
| preprocessing | 18,846 | — | 17,620 | — | — | — | — | main |
| auth | 51,977 | 51,112 | 51,631 | 47,647 | 49,253 | 50,547 | 47,271 | main |
| http_auth | 10,759 | 9,919 | 10,759 | 10,071 | 10,759 | 10,759 | 9,674 | main |
| decision | 9,282 | 5,615 | 9,282 | 5,615 | 9,282 | 9,282 | 5,459 | main |
| pipeline | 50,112 | 26,162 | 50,041 | 26,162 | 29,994 | 29,994 | 26,162 | main |
| hybrid evaluator | 25,252 | 10,793 | 25,249 | 10,835 | 14,970 | 20,504 | 11,641 | main |
| ml plugin | 22,400 | 12,912 | 22,400 | 12,912 | 21,402 | 22,400 | 14,148 | main |
| sdk | client+guardian | +audit/auth/handles/perms | client+guardian | client+guardian | + | + | + | phase2 extras |
| response | full minus coordinator | +coordinator+sdk_plugin+_http | full | partial | full | full | full | phase2 extras |
| adapters | langgraph real, 6 stubs | older | langgraph real | partial | langgraph real | langgraph real | partial | main |
| IBM dashboard | present + 2 defects | — | — | — | — | — | — | main-only |

---

## 15.2 Key findings (VERIFIED, with Phase 3 corrections)

1. **main_candidate is newest/largest for almost all key components** (auth, pipeline, hybrid evaluator, qiskit backend, qsvm, preprocessing, api factory). It is the correct base.

2. **IBM feature is unique to main_candidate and UNTRACKED**: `ibm_quantum.py` (32,264 B, MD5 `3E1DAB37`) and `ibm_quantum_dashboard.js` (23,012 B) exist in **no other directory**. Must be captured first.

3. **phase2 holds unique capability**: `sdk/{audit,auth,handles,permissions}.py` and `response/{engine/coordinator.py, sdk_plugin.py, notifications/_http.py}` are absent from main. These are the concrete "port-or-defer" candidates.

4. **qv2 bundle reconciliation (corrects Phase 3)**: the qv2 7-file bundle is **already present in main** as `artifacts/quantum_model_v2_phase3` (same layout: split.json, training_config.json, joblib, params.json, quantum_preprocessing.json, checksums). Byte comparison: `split.json` and `training_config.json` **identical**; `joblib`, `params.json`, `quantum_preprocessing.json`, `ARTIFACT_CHECKSUMS.sha256` **differ** (payload repacked/re-saved). Phase 3's "qv2 unintegrated" is therefore **downgraded**: only payload provenance parity remains (not full absence).

5. **`sdk/` and `response/` DO exist in main** (corrects Phase 3's "absent"): `sdk/{client.py 34,869, guardian.py 26,162}`, full `response/` engine set. They are simply **not wired into `app.py`**.

6. **PennyLane variant**: phase7/unified carry 13,900 B vs main 13,760 B — compare before choosing (likely small fix).

7. **Adapters**: `langgraph.py` is a real 503-line implementation; `autogen/crewai/generic/google_adk/openai_agents/semantic_kernel` are 33-line stubs with 4 `NotImplementedError`s. Not a regression; a scope reality.

8. **CI**: `ci/repair-pr-checks` (57c9b5c) is 1 commit ahead — the only genuinely unmerged work (gitleaks perms, Mongo port, fail-fast).

---

## 15.3 Selection verdict per conflict

| Decision | Verdict | Basis |
|---|---|---|
| Consolidation base | main_candidate | newest, most complete, true HEAD |
| Auth/detection/backend | main | size + behavior |
| SDK/response extras | preserve phase2; owner decides port | unique modules |
| qv2 model payload | verify provenance, then choose | payload differs |
| PennyLane | compare, likely take larger | small delta |
| IBM feature | capture + commit + fix defects | unique + untracked |
| CI | merge after approval | 1 ahead |

See reports 09/16 for the decision framing and report 12 for owner decisions.
