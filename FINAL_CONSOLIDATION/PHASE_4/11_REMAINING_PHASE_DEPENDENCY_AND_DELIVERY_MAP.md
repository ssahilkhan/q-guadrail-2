# 11 — Remaining Phase Dependency and Delivery Map

Status: Design/recommendation. Maps all carried-forward gaps (G-01…G-28) into Phases 5–9 with dependencies and acceptance criteria. Data: `carried_forward_gap_mapping.csv`.

No new phases are invented; gaps are assigned to the already-approved Phase 5–9 structure.

---

## 11.1 Phase dependency graph

```mermaid
flowchart LR
  P4[Phase 4 complete] --> P5[Phase 5 Consolidation base]
  P5 --> P6[Phase 6 Application + Security Ops wiring]
  P5 --> P7[Phase 7 Detection reliability / integration]
  P6 --> P8[Phase 8 Quantum lab + IBM evidence]
  P7 --> P8
  P5 --> P9[Phase 9 Release/cleanup/docs]
  P6 --> P9
  P7 --> P9
  P8 --> P9
```

Hard dependencies:
- Phase 6 needs Phase 5's clean base + package refactor + IBM capture.
- Phase 8 (hardware evidence) needs Phase 5 durable experiment store and truthful provenance.
- Phase 9 needs all prior acceptance gates.

---

## 11.2 Phase responsibilities and acceptance gates

| Phase | Responsibility | Key gaps | Acceptance |
|---|---|---|---|
| 5 — Consolidation base | snapshot, capture IBM, isolated refactor commit, qv2 provenance, sdk/response candidates, durable IBM store, dep declaration, dashboard fixes, history scoping, loader integrity, CI merge, port reconciliation | G-02,G-03,G-04,G-05,G-06,G-07,G-08,G-09,G-10,G-11,G-12,G-15,G-16,G-17,G-19,G-20,G-23,G-24 | report 10 §10.4 |
| 6 — App + Security Ops wiring | wire response enforcement deliberately, finish adapters or formally defer, VQC decision, UI cleanup, observability | G-13,G-21,G-25,G-26 | BLOCK actually acts; enforcement tested; adapters documented |
| 7 — Detection reliability | detection/decision parity, degraded floors, integration regression, benchmark harness | (reliability) | parity tests + regression suite green |
| 8 — Quantum lab + IBM evidence | labels/benchmark_v1, authorized real-QPU evidence, truthful provenance, no advantage claim, calibration | G-01,G-14,G-22 | one evidenced QPU run (provenance+hash) OR explicit "unvalidated" sign-off |
| 9 — Release/cleanup/docs | CHANGELOG, `.env.example`, illustrative-doc cleanup, release notes, final inventory | G-18,G-27,G-28 | release checklist green; docs accurate |

---

## 11.3 Gap→phase mapping (summary; full CSV committed)

| Gap | Sev | Target |
|---|---|---|
| G-01 no QPU evidence | P0 | 8 |
| G-02 IBM history not persisted | P0 | 5 |
| G-03 runtime dep undeclared | P0 | 5 |
| G-04 global history exposure | P0 | 5 |
| G-05 flashMessage undefined | P1 | 5 (UI) / 6 |
| G-06 measure gate rejected | P1 | 5 / 6 |
| G-07 package refactor incomplete | P1 | 5 |
| G-08 IBM files untracked | P1 | 5 |
| G-09 qv2 bundle provenance | P1 | 5 |
| G-10 phase2 sdk/response absent | P1 | 5 |
| G-11 legacy loader unsafe | P0 | 5 |
| G-12 undeclared deps | P1 | 5 |
| G-13 VQC not wired | P1 | 6/8 |
| G-14 no labels | P1 | 8 |
| G-15 DB port conflict | P2 | 5 |
| G-16 CI Mongo port | P2 | 5 |
| G-17 API port 8080/8000 | P2 | 5 |
| G-18 CHANGELOG drift | P2 | 9 |
| G-19 token persisted | P1 | 5 |
| G-20 ci branch unmerged | P1 | 5 |
| G-21 adapter stubs | P2 | 6 |
| G-22 benchmark_v1 missing | P2 | 8 |
| G-23 AUTHZ docstring stale | P2 | 5 |
| G-24 unbounded IBM store | P2 | 5 |
| G-25 observability leak | P2 | 6 |
| G-26 job-cancel not in UI | P2 | 6 |
| G-27 .env.example incomplete | P2 | 9 |
| G-28 illustrative docs | P2 | 9 |

---

## 11.4 Delivery rules (apply to every phase)

- Preserve-first; additive migrations only; no history rewrite.
- Every change ships with a test and a provenance note.
- No secret in code, logs, or reports.
- No quantum-advantage or hardware claim without evidence.
- Each phase ends with a verification pass against its acceptance gate before the next starts.
