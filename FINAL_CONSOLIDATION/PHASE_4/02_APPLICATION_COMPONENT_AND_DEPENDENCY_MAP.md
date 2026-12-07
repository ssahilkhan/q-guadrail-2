# 02 — Application Component and Dependency Map

Status: Phase 4 evidence report. Read-only. Companion data: `architecture_component_inventory.csv`, `component_dependency_matrix.csv`.

---

## 2.1 Layer model (VERIFIED)

```mermaid
flowchart TB
  subgraph L0["L0 Entry"]
    A1[asgi.py]; A2[main.py]; A3[run.py 8080]; A4[api/index.py]; A5[Dockerfile 8000]; A6[cli]
  end
  subgraph L1["L1 HTTP"]
    B1[create_app]; B2[middleware chain]; B3[v1 router 51]; B4[health 3]; B5[auth 4]; B6[/ui]; B7[/metrics]
  end
  subgraph L2["L2 Services"]
    C1[analysis]; C2[scan]; C3[training]; C4[dataset]; C5[reporting]; C6[security_dashboard]; C7[analytics]; C8[job_runner]; C9[model_inventory]; C10[research]; C11[artifacts]
  end
  subgraph L3["L3 Core Domain"]
    D1[threat plugin]; D2[rule engine]; D3[ml inference]; D4[hybrid evaluator]; D5[decision]; D6[detection_status]
  end
  subgraph L4["L4 Quantum"]
    E1[qsvm]; E2[vqc]; E3[feature_maps]; E4[kernels]; E5[preprocessing]; E6[fusion]; E7[backend_manager]; E8[sim/aer/pennylane/ibm]
  end
  subgraph L5["L5 Persistence/Ops"]
    F1[mongo client]; F2[analysis_history]; F3[users]; F4[api_keys]; F5[token_blocklist]; F6[secret_manager]; F7[audit]
  end
  subgraph L6["L6 Unwired"]
    G1[response engines]; G2[playbooks/quarantine]; G3[sdk client/guardian]; G4[risk]; G5[policy]; G6[adapters]
  end
  A1-->B1; A2-->B1; B1-->B2-->B3; B3-->C1 & C2 & C3 & C4 & C5 & C6 & C7 & C9 & C10
  C1-->D1-->D2 & D3-->D4-->D5 & D6
  D3-->E1; C2-->E1; E1-->E3 & E4 & E5; D4-->E6; E1-->E7-->E8
  C1-->F2; B5-->F3; B6-->F4; B2-->F5; B1-->F6; C2-->F7
  C1-. partial .->G4 & G5; G6-.->G4
  G1 & G2 & G3 x-.-x L2
  style L6 stroke-dasharray:5 5
```

---

## 2.2 Component inventory (VERIFIED; full list in CSV)

Entities and wiring status summary:

- **Live & central**: `create_app`, middleware chain, v1 router, services (analysis/scan/training/dataset/reporting/analytics/security_dashboard), threat plugin, rule engine, ML inference + hybrid evaluator, decision engine, detection_status, Mongo client + 3 repositories, secret_manager, audit.
- **Conditional/live**: QSVM, feature maps, kernels, quantum preprocessing, fusion (scan uses `weighted_voting`), backend manager (simulator/Qiskit/PennyLane).
- **Implemented-not-wired**: VQC (simulator only, not in scan), IBM runtime path (present, untested), full response engine, SDK client/guardian, most policy engine.
- **Mixed**: adapters (`langgraph` real 503 lines; `autogen/crewai/generic/google_adk/openai_agents/semantic_kernel` = 33-line `NotImplementedError` stubs).
- **Uncommitted**: IBM endpoints (8), IBM dashboard, IBM integration test.

---

## 2.3 Dependency relationships (VERIFIED)

```mermaid
flowchart LR
  settings --> create_app
  middleware --> create_app
  validate[validate_route_permissions] --> create_app
  create_app --> routers
  routers --> services
  services --> plugin[threat_plugin]
  plugin --> normalize
  plugin --> validate
  plugin --> features
  plugin --> rules[rule_engine]
  plugin --> infer[inference_engine]
  plugin --> decide[decision_engine]
  plugin --> status[detection_status]
  infer --> hybrid[hybrid_evaluator]
  hybrid --> cmv2[campaign_model_v2]
  hybrid --> qsvm
  qsvm --> kernels
  qsvm --> feature_maps
  scan --> provider[scan_quantum_provider]
  provider --> qsvm
  provider --> manager[backend_manager]
  manager --> sim
  manager --> aer
  manager --> pennylane
  manager --> ibm
  ibm --> secret[secret_manager quantum.runtime]
  analysis --> risk
  risk --> policy
  response --> config
  response --> playbooks
  response --> pluginreg[plugin_registry]
  sdk --> http
```

---

## 2.4 Startup dependency order (VERIFIED)

1. `settings` (`config/settings.py`) — reads env; `AUTHZ_MODE` default **enforce**, production validator rejects non-enforce (`:186-187`).
2. Logging configured.
3. `SecretManager` initialised (env provider).
4. Mongo client connects; index-ensuring routines run for analysis history, users, blocklist, api keys.
5. Services instantiated on `app.state`.
6. `validate_route_permissions()` verifies every route's required-permission declaration; **startup fails on any gap**.
7. Routers mounted; `/ui` and `/metrics` mounted last.

If Mongo is unreachable, startup health-dependent behavior is degraded but the app object still builds (lifespan reconnect semantics — verify in Phase 5 before hardening).

---

## 2.5 Coupling risks (VERIFIED + RECOMMENDATION)

| Risk | Evidence | Recommendation |
|---|---|---|
| Monolith fan-in into `analysis_service` | imports risk/policy + plugin + repo | keep; treat as composition root |
| Unwired response/SDK/policy | no app.py imports | do NOT claim they are live; wire deliberately in Phase 5/6 |
| Quantum optionality leak | VQC present but not in scan | keep research-only; never silently force |
| Backend manager lazy init | `manager.py` lazy | keep; document hardware precondition |
| Secret access bypass | some direct env reads | centralise through SecretManager (Phase 5) |
| Service/page coupling to files | reporting/datasets on disk | keep; define ownership/retention in 07 |

No dependency was changed in Phase 4.
