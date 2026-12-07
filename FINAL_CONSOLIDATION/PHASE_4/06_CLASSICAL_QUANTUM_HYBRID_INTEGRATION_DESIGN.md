# 06 — Classical / Quantum Hybrid Integration Design

Status: Phase 4 design report. **Recommendation**, grounded in verified current behavior. No code changed.

Scope: define the boundary between classical security operations and the quantum research lab so that integration is deliberate, bounded, and evidence-based — and so quantum can never destabilise live scans.

---

## 6.1 The three coexistence modes (RECOMMENDATION)

```mermaid
flowchart TB
  REQ[live scan request] --> CL[classical detection + decision]
  CL --> V[verdict]
  CL -. optional, bounded .-> QS[QSVM scoring]
  QS --> FUSE[weighted_voting fusion]
  FUSE --> V
  subgraph Research["Research lab (never inline with live verdict)"]
    VQC[VQC experiments]
    HW[IBM hardware runs]
  end
  VQC -. offline only .-> REP[(experiment store)]
  HW -. offline only .-> REP
```

- **Mode 1 (default, live):** classical rules + classical ML produce the verdict. Quantum off.
- **Mode 2 (optional, live, bounded):** QSVM contributes a score fused via `weighted_voting`, inside the existing 20 s / 2-worker / first-N-feature envelope. Failure or timeout falls back to classical (degraded floors already exist).
- **Mode 3 (research, offline):** VQC and IBM hardware experiments run outside the request path and never alter a live verdict.

VQC is **not** wired into scans (G-13) and stays Mode 3 unless an explicit owner decision moves it to Mode 2.

---

## 6.2 Boundary rules (VERIFIED constraints → RECOMMENDATION)

| Boundary | Verified current state | Rule |
|---|---|---|
| Live verdict ownership | Decision engine is classical/rule-based | Quantum never overrides; at most contributes a fused score |
| QSVM in scan | Optional, bounded (20 s, 2 workers, first-N) | Keep envelope; never raise silently |
| VQC | Simulator-only, not wired | Research-only |
| Fusion | 6/6 implemented; scan uses `weighted_voting` | Keep one live strategy; others experimental |
| Hardware | Code path, no QPU evidence | Out of live path; explicit authorized runs only |
| Provenance | `execution_kind` currently always `hardware` | Must be truthful before any use |
| Failure behavior | unavailable→REVIEW, degraded→WARN | Preserve fail-safe floors |
| Decision inputs | `risk_score` does not drive decision | Keep decision explainable; do not smuggle quantum scores in as authority |

---

## 6.3 Data and evidence contract

- Every quantum-influenced result must record: whether quantum was used, which model/feature map, backend, `execution_kind`, and fusion weights.
- Results must be reproducible (model hash + preprocessing hash + seed).
- No quantum-advantage claim is permitted without controlled evidence. Existing Phase 2 evidence is negative (QSVM AUC 0.500) and must be cited honestly (G-14 evidence).
- Quantum contribution is **additive and optional**, never a gating dependency for correctness.

---

## 6.4 Integration seams (where Phase 5/6 work attaches)

1. `ml/inference/engine.py` + `evaluation/pipeline.py` — the optional QSVM hook (already exists).
2. `quantum/fusion/strategies/*` — keep `weighted_voting` as the single live strategy; gate others behind config.
3. `api/v1/endpoints/{analysis,scans}.py` — expose an explicit `quantum: bool`/mode flag; default off.
4. `api/v1/endpoints/ibm_quantum.py` — lab-facing; never called by live analysis.
5. Persistence — shared experiment/provenance store (report 05 §5.2, report 07).

```mermaid
sequenceDiagram
  participant C as Client
  participant A as analysis endpoint
  participant E as inference engine
  participant Q as QSVM (optional)
  participant F as fusion weighted_voting
  participant D as decision engine
  C->>A: analyze(mode=hybrid?)
  A->>E: classical score
  alt hybrid enabled and available
    E->>Q: score (bounded 20s)
    Q-->>F: quantum score or timeout
    F-->>E: fused score
  end
  E->>D: findings + status
  D-->>A: verdict (classical authority)
  A-->>C: report with quantum provenance
```

---

## 6.5 Explicit anti-goals

- Do not make quantum mandatory to start the app or serve a request.
- Do not route live scans to IBM hardware.
- Do not present research VQC as a production detector.
- Do not let a quantum timeout turn a safe verdict unsafe (fail-safe floors stay).
- Do not claim advantage.

This design is carried into the Phase 5 sequence (report 10) and the decision package (report 12).
