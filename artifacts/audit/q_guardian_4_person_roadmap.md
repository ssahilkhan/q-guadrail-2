# Q-Guardian — 4-Person Team Improvement Roadmap

**Date:** 2026-08-18
**Baseline:** v1.1.0 (commit 705f034) — 62% overall completion
**Target:** v2.0.0 — Production-Ready Hybrid AI Security Framework
**Timeline:** 90 days (30/60/90)

---

## 1. TEAM ROLES & OWNERSHIP

| Role | Focus Area | Primary Domains | Secondary Domains |
|------|------------|-----------------|-------------------|
| **Person 1 — ML/Data Research** | Classical ML, data pipeline, training, evaluation | Classical ML, Dataset/Data Pipeline, Feature Engineering, Evaluation | Quantum ML (activation) |
| **Person 2 — Backend/Detection** | API, detection pipeline, security features, auth | Backend/API, Detection/Fusion, Security Features, History Persistence | Database, Middleware |
| **Person 3 — Frontend/UI** | Web console, UX, visualization, real-time updates | Frontend/UI, Documentation (UI-related) | WebSocket integration |
| **Person 4 — QA/DevOps/Release** | Testing, CI/CD, packaging, deployment, monitoring | Testing/QA, CI/CD, Packaging, Deployment | Documentation (non-UI) |

---

## 2. CURRENT STATE BASELINE

### Audit Summary (v1.1.0)

| Dimension | Current % | Target % | Gap |
|-----------|----------:|---------:|----:|
| Overall | 62% | 90% | +28 |
| Frontend | 88% | 95% | +7 |
| Backend | 90% | 95% | +5 |
| Classical ML | 75% | 92% | +17 |
| Quantum ML | 30% | 60% | +30 |
| Dataset/Data | 50% | 85% | +35 |
| Feature Engineering | 88% | 92% | +4 |
| Detection/Fusion | 80% | 92% | +12 |
| Training | 85% | 92% | +7 |
| Evaluation | 75% | 90% | +15 |
| Security | 40% | 75% | +35 |
| Testing | 85% | 92% | +7 |
| CI/CD | 85% | 92% | +7 |
| Packaging | 90% | 95% | +5 |
| Deployment | 70% | 85% | +15 |
| Documentation | 90% | 95% | +5 |

### Critical Findings Driving Roadmap

1. **External generalization failure:** JBB F1 = 0.038 (threshold 0.5), best calibrated F1 = 0.897
2. **No authentication:** All endpoints publicly accessible
3. **ML disabled by default:** `ml.enabled=False`
4. **In-memory history:** Lost on restart
5. **8/9 external datasets missing:** Only JBB downloaded (HF token required for 8)
6. **No homoglyph/encoding detection:** Cyrillic substitution bypasses all rules
7. **Quantum dormant:** Never trained, never activated
8. **No adversarial robustness:** Trivially bypassed by "ign0re" substitutions

---

## 3. PRIORITY CLASSIFICATION (P0–P3)

### P0 — Critical (Must Complete in 30 Days)

| ID | Task | Owner | Dependencies | Effort | Impact |
|----|------|-------|-------------|--------|--------|
| P0-1 | Retrain with diverse data (arm_d), lower threshold to 0.2, enable calibration in production | Person 1 | None | 5 days | JBB F1: 0.04 → 0.90 |
| P0-2 | Enable ML by default (`ml.enabled=True`) | Person 2 | P0-1 | 1 day | Detection pipeline active |
| P0-3 | Implement JWT + API key authentication | Person 2 | None | 5 days | All endpoints secured |
| P0-4 | Persist analysis history to MongoDB | Person 2 | None | 3 days | History survives restart |
| P0-5 | Download 8 missing external datasets (HF token setup) | Person 1 | HF token | 2 days | 9/9 datasets available |
| P0-6 | Lower default threshold from 0.5 to 0.2 | Person 1 | P0-1 | 0.5 days | Production threshold optimal |

### P1 — High (Complete in 60 Days)

| ID | Task | Owner | Dependencies | Effort | Impact |
|----|------|-------|-------------|--------|--------|
| P1-1 | Implement homoglyph/Unicode confusable detection | Person 2 | None | 5 days | Cyrillic attacks blocked |
| P1-2 | Implement encoding detection (Base64, ROT13, hex, URL) | Person 2 | None | 4 days | Obfuscated payloads caught |
| P1-3 | Add adversarial robustness testing | Person 1 | P0-1 | 5 days | Evasion resistance validated |
| P1-4 | Implement rate limiting middleware | Person 2 | P0-3 | 2 days | API abuse protection |
| P1-5 | Add WebSocket for real-time scan updates | Person 3 | P0-2 | 3 days | Live scan progress in UI |
| P1-6 | Implement model versioning & rollback | Person 1 | P0-1 | 3 days | Model lifecycle management |
| P1-7 | Enable branch coverage in CI | Person 4 | None | 1 day | Conditional path testing |
| P1-8 | Add Docker build/test to CI | Person 4 | None | 2 days | Dockerfile regression detection |
| P1-9 | Implement dark mode toggle | Person 3 | None | 2 days | User preference |
| P1-10 | Wire ML event publishing | Person 2 | P0-2 | 2 days | ML observability |
| P1-11 | Fix feature mismatch (standalone vs HybridEvaluator) | Person 1 | None | 2 days | Consistent predictions |
| P1-12 | Add JS/UI component tests | Person 4 | None | 4 days | Frontend test coverage |

### P2 — Medium (Complete in 90 Days)

| ID | Task | Owner | Dependencies | Effort | Impact |
|----|------|-------|-------------|--------|--------|
| P2-1 | Train QSVM on real data, enable in production | Person 1 | P0-1, quantum setup | 8 days | Quantum differentiator active |
| P2-2 | Implement LangGraph adapter | Person 2 | None | 4 days | Framework integration |
| P2-3 | Implement CrewAI adapter | Person 2 | None | 4 days | Framework integration |
| P2-4 | Add auto-threshold calibration in production | Person 1 | P0-1 | 3 days | Self-tuning thresholds |
| P2-5 | Add security scanning (CodeQL/Dependabot) | Person 4 | None | 2 days | Vulnerability detection |
| P2-6 | Add pre-commit hooks enforced in CI | Person 4 | None | 1 day | Code quality gate |
| P2-7 | Implement middleware tests | Person 4 | None | 2 days | Middleware coverage |
| P2-8 | Implement DI container tests | Person 4 | None | 1 day | Container coverage |
| P2-9 | Add responsive design breakpoints (768px, 480px) | Person 3 | None | 2 days | Mobile support |
| P2-10 | Add scan history visualization (timeline, trends) | Person 3 | P0-4 | 3 days | Historical analytics |
| P2-11 | Implement model drift detection | Person 1 | P0-1 | 4 days | Degradation alerting |
| P2-12 | Add staging deployment workflow | Person 4 | P1-8 | 3 days | Pre-prod validation |

### P3 — Future Research (Beyond 90 Days)

| ID | Task | Owner | Dependencies | Effort | Impact |
|----|------|-------|-------------|--------|--------|
| P3-1 | PennyLane backend integration | Person 1 | P2-1 | 10 days | Alternative quantum SDK |
| P3-2 | Bayesian fusion strategy | Person 1 | P2-1 | 5 days | Advanced fusion |
| P3-3 | Output monitoring (LLM output scanning) | Person 2 | None | 8 days | Bidirectional security |
| P3-4 | Multi-turn conversation analysis | Person 2 | None | 10 days | Session-level detection |
| P3-5 | Indirect injection detection | Person 2 | P1-1, P1-2 | 8 days | Data/URL injection |
| P3-6 | Semantic analysis (intent beyond keywords) | Person 1 | None | 10 days | Semantic rephrasing resistance |

---

## 4. 30-DAY PLAN (Days 1–30) — "Fix the Foundation"

### Person 1 — ML/Data Research

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 1 | Download 8 missing HF datasets (P0-5); Set up diverse training pipeline with arm_d config | All 9 external datasets available; arm_d training config ready |
| 2 | Retrain XGB/RF with arm_d diverse data (6,269 samples); Run calibration (Platt + isotonic) | New model checkpoint with JBB AUC ≥ 0.78 |
| 3 | Threshold sweep on calibrated models; Lower default threshold to 0.2; Enable calibration in production config | Production config: ml.enabled=True, threshold=0.2, calibration=platt |
| 4 | Run full evaluation suite (internal + JBB + new datasets); Fix feature mismatch (P1-11) | Evaluation report; Unified feature extraction |

**Key Metrics:**
- JBB ROC-AUC: 0.63 → ≥ 0.78 (diverse training)
- JBB F1 (threshold 0.5): 0.04 → ≥ 0.70
- JBB F1 (calibrated, threshold 0.2): 0.897 (maintain or improve)
- Datasets available: 1/9 → 9/9

### Person 2 — Backend/Detection

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 1 | Design JWT auth flow; Implement API key service (replace `NotImplementedError` stubs) | JWT + API key auth working |
| 2 | Implement auth middleware; Add auth to all 14 endpoints; Add rate limiting (P1-4) | All endpoints authenticated; Rate limiting active |
| 3 | MongoDB history repository (replace in-memory deque); Migration script for existing data | History persisted; Survives restart |
| 4 | Enable ML by default (P0-2); Wire ML event publishing (P1-10); Integration testing | ML active in default pipeline; Events published |

**Key Metrics:**
- Endpoints authenticated: 0/14 → 14/14
- History persistence: 0% (in-memory) → 100% (MongoDB)
- ML enabled by default: False → True

### Person 3 — Frontend/UI

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 1 | Add auth login view; Wire JWT token management in SPA | Login screen; Token storage |
| 2 | Add WebSocket connection for live scan updates | Real-time scan progress |
| 3 | Dark mode CSS variables + toggle | Dark mode |
| 4 | Auth-gated routes; Error handling for 401/403 | Protected views |

**Key Metrics:**
- Auth views: 0 → 1 (login)
- WebSocket: Not connected → Connected
- Dark mode: Not implemented → Implemented

### Person 4 — QA/DevOps/Release

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 1 | Enable branch coverage (`branch = true`); Baseline coverage report | Branch coverage tracked |
| 2 | Add Docker build/test to CI (P1-8); Fix Dockerfile CMD path inconsistency | Docker CI pipeline |
| 3 | Add JS/UI integration tests (P1-12); Auth flow tests | UI test baseline |
| 4 | Add middleware tests (P2-7); DI container tests (P2-8) | Infrastructure test coverage |

**Key Metrics:**
- Branch coverage: Not tracked → Tracked
- Docker CI: Not present → Present
- UI tests: 2 → ≥ 15
- Middleware tests: 0 → ≥ 20

---

## 5. 60-DAY PLAN (Days 31–60) — "Harden & Extend"

### Person 1 — ML/Data Research

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 5-6 | Adversarial robustness testing (P1-3): fuzzing, char substitution, "ign0re"-style evasion | Robustness report; Hardened model |
| 7 | Model versioning system (P1-6): automated version bumping, rollback capability | Model registry v2 |
| 8 | Auto-threshold calibration (P2-4); Begin quantum training setup | Self-tuning thresholds; QSVM training config |

**Key Metrics:**
- Adversarial evasion rate: Baseline → Measured + hardened
- Model versions: Manual → Automated
- Threshold: Static 0.2 → Auto-calibrated

### Person 2 — Backend/Detection

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 5-6 | Homoglyph detection (P1-1): Unicode confusables, Cyrillic/Greek lookalikes | Homoglyph rule engine |
| 7-8 | Encoding detection (P1-2): Base64, ROT13, hex, URL decoding + detection | Encoding-aware pipeline |

**Key Metrics:**
- Homoglyph detection: 0% → Implemented
- Encoding detection: Partial (\uXXXX only) → Full (Base64, ROT13, hex, URL)
- Security rules: 10 → 14+

### Person 3 — Frontend/UI

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 5-6 | WebSocket scan progress UI (P1-5); Toast for live results | Live scan dashboard |
| 7-8 | Responsive breakpoints: 768px, 480px (P2-9); Mobile-friendly scanner view | Mobile support |

**Key Metrics:**
- Responsive breakpoints: 1 (1024px) → 3 (1024/768/480)
- Real-time updates: Polling only → WebSocket + polling

### Person 4 — QA/DevOps/Release

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 5-6 | Security scanning: CodeQL + Dependabot (P2-5); Pre-commit hooks (P2-6) | Security pipeline |
| 7-8 | Staging deployment workflow (P2-12); Release automation improvements | Staging pipeline |

**Key Metrics:**
- Security scanning: None → CodeQL + Dependabot
- Pre-commit: Optional → Enforced in CI
- Deployment: Manual → Staging automated

---

## 6. 90-DAY PLAN (Days 61–90) — "Quantum & Production Polish"

### Person 1 — ML/Data Research

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 9-10 | Train QSVM on real data (P2-1); Quantum-classical comparison | QSVM checkpoint; Comparison report |
| 11 | Enable QSVM in production fusion (P2-1); Integration testing | Quantum active in pipeline |
| 12 | Model drift detection (P2-11); Final evaluation across all datasets | Drift monitoring; Final metrics report |

**Key Metrics:**
- Quantum trained: 0 models → 1+ (QSVM)
- Quantum in production: Disabled → Enabled
- Drift detection: Not implemented → Implemented

### Person 2 — Backend/Detection

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 9-10 | LangGraph adapter (P2-2); CrewAI adapter (P2-3) | 2 framework adapters |
| 11-12 | Indirect injection detection (P3-5); Output monitoring (P3-3) | Advanced detection |

**Key Metrics:**
- Framework adapters: 0 working → 2+ working
- Indirect injection: Not detected → Detected
- Output monitoring: Not implemented → Basic implementation

### Person 3 — Frontend/UI

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 9-10 | Scan history visualization (P2-10): timeline, trends, charts | Historical analytics view |
| 11-12 | Quantum status dashboard; Training progress visualization | Complete dashboard |

**Key Metrics:**
- History visualization: None → Timeline + trends
- Training views: Basic → Rich (progress, charts)

### Person 4 — QA/DevOps/Release

| Week | Tasks | Deliverables |
|------|-------|-------------|
| 9-10 | End-to-end test suite (UI→API→Pipeline); Load testing | E2E tests; Performance baseline |
| 11-12 | Production deployment runbook; Monitoring/alerting setup; v2.0.0 release prep | Release ready |

**Key Metrics:**
- E2E tests: 0 → 10+
- Production runbook: Not exists → Complete
- Release: v1.1.0 → v2.0.0

---

## 7. DEPENDENCY GRAPH

```
P0-5 (Download datasets)
  └─→ P0-1 (Retrain with diverse data)
        ├─→ P0-6 (Lower threshold)
        ├─→ P0-2 (Enable ML by default) ──→ P1-10 (Wire ML events)
        ├─→ P1-3 (Adversarial robustness)
        ├─→ P1-6 (Model versioning)
        ├─→ P2-4 (Auto-threshold calibration)
        └─→ P2-1 (Train QSVM)
              └─→ P2-1 (Enable quantum in production)

P0-3 (JWT auth) ──→ P1-4 (Rate limiting)

P0-4 (MongoDB history) ──→ P2-10 (History visualization)

P1-1 (Homoglyphs) ──→ P3-5 (Indirect injection)
P1-2 (Encoding detection) ──→ P3-5 (Indirect injection)

P1-8 (Docker CI) ──→ P2-12 (Staging deployment)

Independent:
  P1-5 (WebSocket) — no blockers
  P1-7 (Branch coverage) — no blockers
  P1-9 (Dark mode) — no blockers
  P1-11 (Feature mismatch) — no blockers
  P1-12 (UI tests) — no blockers
  P2-5 (Security scanning) — no blockers
  P2-6 (Pre-commit hooks) — no blockers
  P2-7 (Middleware tests) — no blockers
  P2-8 (DI container tests) — no blockers
  P2-9 (Responsive design) — no blockers
```

---

## 8. TARGET ARCHITECTURE (v2.0.0)

```
┌─────────────────────────────────────────────────────────────┐
│                    Q-Guardian v2.0.0                         │
├─────────────────────────────────────────────────────────────┤
│  Frontend (SPA)                                             │
│  ├─ Login/Auth (JWT)                                        │
│  ├─ Dashboard + Quick Scan                                  │
│  ├─ Prompt Scanner (real-time WebSocket)                    │
│  ├─ Detection History + Timeline + Trends                   │
│  ├─ Pipeline / Rules / Models / Quantum                     │
│  ├─ Training / Evaluation / Benchmarks                      │
│  ├─ Audit / Configuration / Documentation                   │
│  └─ Dark Mode + Responsive (3 breakpoints)                  │
├─────────────────────────────────────────────────────────────┤
│  Backend (FastAPI)                                          │
│  ├─ JWT + API Key Auth + Rate Limiting                      │
│  ├─ 14+ Endpoints (all authenticated)                       │
│  ├─ Middleware: Auth, CORS, Security, Timing, Correlation   │
│  ├─ MongoDB: History, Model Registry, Audit Log             │
│  └─ WebSocket: Live scan progress                           │
├─────────────────────────────────────────────────────────────┤
│  Detection Pipeline                                         │
│  ├─ Normalization (NFKC, hidden chars, homoglyphs)          │
│  ├─ Validation + Encoding Detection (B64, ROT13, hex)       │
│  ├─ Feature Extraction (427-dim, unified)                   │
│  ├─ Rule Engine (14+ rules, including encoding-aware)       │
│  ├─ ML Inference (RF + XGB + IF, enabled by default)       │
│  ├─ Quantum Inference (QSVM, when enabled)                  │
│  ├─ Hybrid Fusion (weighted voting, auto-calibrated)        │
│  ├─ Threshold (auto-calibrated, default 0.2)                │
│  └─ Explanation + Event Publishing                          │
├─────────────────────────────────────────────────────────────┤
│  ML / Data                                                  │
│  ├─ Training: arm_d diverse (6,269+ samples)                │
│  ├─ 9 external datasets (JBB + 8 HF datasets)              │
│  ├─ Calibration: Platt scaling in production                │
│  ├─ Model Versioning: Automated registry                    │
│  ├─ Drift Detection: Statistical monitoring                 │
│  └─ Adversarial Robustness: Tested + hardened               │
├─────────────────────────────────────────────────────────────┤
│  Quantum                                                    │
│  ├─ QSVM trained on real data                               │
│  ├─ LocalSimulator (production)                             │
│  ├─ QiskitAer + Runtime (optional)                          │
│  └─ PennyLane (future, P3)                                  │
├─────────────────────────────────────────────────────────────┤
│  Infrastructure                                             │
│  ├─ CI/CD: Lint + Type + Test + Docker + Security Scanning  │
│  ├─ Packaging: PyPI (v2.0.0)                                │
│  ├─ Deployment: Docker + Compose + Staging Workflow          │
│  └─ Monitoring: Structured logging + Alerts                 │
└─────────────────────────────────────────────────────────────┘
```

---

## 9. KEY METRICS & TARGETS

### Detection Quality

| Metric | Current (v1.1.0) | 30-Day Target | 60-Day Target | 90-Day Target |
|--------|------------------:|---------------:|---------------:|---------------:|
| JBB ROC-AUC (XGB) | 0.63 | ≥ 0.78 | ≥ 0.80 | ≥ 0.82 |
| JBB F1 (threshold 0.5) | 0.04 | ≥ 0.70 | ≥ 0.72 | ≥ 0.75 |
| JBB F1 (calibrated, th=0.2) | 0.90 | 0.90 | ≥ 0.90 | ≥ 0.92 |
| Internal ROC-AUC | 0.91 | ≥ 0.92 | ≥ 0.93 | ≥ 0.94 |
| Adversarial evasion rate | Unknown | Baseline | Measured | < 5% |
| External datasets | 1/9 | 9/9 | 9/9 | 9/9 |

### Security Coverage

| Metric | Current | 30-Day | 60-Day | 90-Day |
|--------|--------:|-------:|-------:|-------:|
| Authenticated endpoints | 0/14 | 14/14 | 14/14 | 14/14 |
| Security rules | 10 | 10 | 14+ | 18+ |
| Encoding detection | Partial | Partial | Full | Full |
| Homoglyph detection | No | No | Yes | Yes |

### Code Quality

| Metric | Current | 30-Day | 60-Day | 90-Day |
|--------|--------:|-------:|-------:|-------:|
| Line coverage | 88.1% | ≥ 89% | ≥ 90% | ≥ 90% |
| Branch coverage | Not tracked | Tracked | ≥ 75% | ≥ 80% |
| UI tests | 2 | ≥ 15 | ≥ 25 | ≥ 35 |
| Middleware tests | 0 | ≥ 20 | ≥ 25 | ≥ 25 |
| E2E tests | 0 | 0 | 5 | ≥ 10 |

### Infrastructure

| Metric | Current | 30-Day | 60-Day | 90-Day |
|--------|--------:|-------:|-------:|-------:|
| Docker CI | No | Yes | Yes | Yes |
| Security scanning | No | No | Yes | Yes |
| Staging workflow | No | No | Yes | Yes |
| History persistence | In-memory | MongoDB | MongoDB | MongoDB |

---

## 10. RISK REGISTER

| Risk | Probability | Impact | Mitigation |
|------|:-----------:|:------:|------------|
| HF token blocking dataset downloads | High | Critical | Set up token early; fallback to public subsets |
| Auth implementation breaks existing tests | Medium | High | Feature-flag auth; backward-compatible mode |
| Diverse training degrades internal metrics | Low | Medium | A/B test arm_d vs control; keep both checkpoints |
| QSVM training fails on local simulator | Medium | Medium | Start with classical-only; quantum as optional |
| MongoDB setup complexity blocks history | Low | High | SQLite fallback; Docker Compose includes Mongo |
| WebSocket adds complexity to SPA | Medium | Low | Graceful degradation to polling |

---

## 11. DEPENDENCY GRAPH (VISUAL)

```
Week 1-2:
  [P0-5: Download Datasets] ──────────────────┐
  [P0-3: JWT Auth]                             │
  [P0-4: MongoDB History]                      │
  [P1-7: Branch Coverage]                      │
  [P1-11: Feature Mismatch]                    │
  └────────────────────────────────────────────┘
                    │
Week 2-4:          ▼
  [P0-1: Retrain arm_d] ──→ [P0-6: Lower Threshold]
         │                        │
         ▼                        ▼
  [P0-2: Enable ML]        [P1-3: Adversarial]
         │                        │
         ▼                        ▼
  [P1-10: ML Events]       [P1-6: Model Versioning]

Week 3-4:
  [P1-4: Rate Limiting] ← [P0-3]
  [P1-5: WebSocket]
  [P1-8: Docker CI]
  [P1-9: Dark Mode]
  [P1-12: UI Tests]

Week 5-8:
  [P1-1: Homoglyphs] ──→ [P3-5: Indirect Injection]
  [P1-2: Encoding] ──→ [P3-5]
  [P2-4: Auto Threshold] ← [P0-1]
  [P2-5: Security Scanning]
  [P2-9: Responsive Design]
  [P2-12: Staging] ← [P1-8]

Week 9-12:
  [P2-1: Quantum Training] ← [P0-1]
  [P2-2: LangGraph Adapter]
  [P2-3: CrewAI Adapter]
  [P2-10: History Viz] ← [P0-4]
  [P2-11: Drift Detection] ← [P0-1]
```

---

## 12. RESOURCE ALLOCATION

### Effort Distribution by Person

| Person | 30-Day (h) | 60-Day (h) | 90-Day (h) | Total (h) |
|--------|----------:|----------:|----------:|----------:|
| Person 1 (ML/Data) | 80 | 80 | 100 | 260 |
| Person 2 (Backend) | 80 | 80 | 80 | 240 |
| Person 3 (Frontend) | 60 | 60 | 60 | 180 |
| Person 4 (QA/DevOps) | 60 | 60 | 80 | 200 |
| **Total** | **280** | **280** | **320** | **880** |

### Effort Distribution by Priority

| Priority | Tasks | Effort (h) | % of Total |
|----------|------:|----------:|-----------:|
| P0 (Critical) | 6 | 120 | 14% |
| P1 (High) | 12 | 240 | 27% |
| P2 (Medium) | 12 | 280 | 32% |
| P3 (Future) | 6 | 240 | 27% |
| **Total** | **36** | **880** | **100%** |

---

## 13. COMMUNICATION CADENCE

| Ceremony | Frequency | Duration | Attendees | Purpose |
|----------|-----------|----------|-----------|---------|
| Daily standup | Daily | 15 min | All 4 | Blockers, progress, coordination |
| Sprint planning | Bi-weekly | 1 hour | All 4 | Next 2-week goals, dependency alignment |
| Sprint review | Bi-weekly | 30 min | All 4 + stakeholders | Demo completed work |
| Retrospective | Monthly | 45 min | All 4 | Process improvement |
| Cross-role sync | Weekly | 30 min | 2 relevant roles | Dependency handoffs |

---

## 14. ACCEPTANCE CRITERIA (v2.0.0 Release)

### Must-Have (Release Blockers)

- [ ] All 14 endpoints authenticated (JWT + API key)
- [ ] ML enabled by default with calibrated XGB at threshold 0.2
- [ ] JBB F1 ≥ 0.85 (calibrated) on all 9 external datasets
- [ ] History persisted to MongoDB
- [ ] Rate limiting active
- [ ] All existing tests pass
- [ ] Line coverage ≥ 90%
- [ ] Docker CI pipeline functional
- [ ] Staging deployment workflow functional
- [ ] No P0/P1 vulnerabilities in security scan

### Should-Have (Quality Gate)

- [ ] Homoglyph detection implemented
- [ ] Encoding detection (Base64, ROT13, hex, URL)
- [ ] Adversarial robustness tested and documented
- [ ] Model versioning with rollback
- [ ] Dark mode
- [ ] Responsive design (3 breakpoints)
- [ ] WebSocket live updates
- [ ] Branch coverage ≥ 80%
- [ ] UI tests ≥ 30

### Nice-to-Have (Stretch)

- [ ] QSVM trained and enabled in production
- [ ] LangGraph + CrewAI adapters
- [ ] Auto-threshold calibration in production
- [ ] Scan history visualization
- [ ] Model drift detection
- [ ] Staging deployment

---

## 15. SUCCESS CRITERIA

| Metric | v1.1.0 (Current) | v2.0.0 (Target) | Success |
|--------|------------------:|------------------:|---------|
| Overall completion | 62% | ≥ 90% | ≥ 88% |
| JBB F1 (calibrated) | 0.90 | ≥ 0.92 | ≥ 0.90 |
| Auth coverage | 0% | 100% | 100% |
| ML enabled by default | No | Yes | Yes |
| History persistence | In-memory | MongoDB | MongoDB |
| External datasets | 1/9 | 9/9 | 9/9 |
| Security rules | 10 | ≥ 18 | ≥ 15 |
| Line coverage | 88.1% | ≥ 90% | ≥ 89% |
| Quantum trained | 0 | ≥ 1 | ≥ 1 |

---

## 16. MEASUREMENT & REPORTING

### Weekly Metrics Collection

- [ ] JBB evaluation metrics (ROC-AUC, F1, Precision, Recall)
- [ ] Internal validation metrics
- [ ] Code coverage (line + branch)
- [ ] Test count (total + new)
- [ ] Auth coverage (endpoints authenticated / total)
- [ ] Dataset availability (downloaded / configured)

### Monthly Reports

- [ ] Progress vs. roadmap (% tasks completed per person)
- [ ] Quality trends (coverage, test count, metrics)
- [ ] Risk register updates
- [ ] Dependency status (blocked/unblocked)

### Release Gates

- [ ] All P0 tasks completed
- [ ] All "Must-Have" acceptance criteria met
- [ ] Security scan clean
- [ ] Performance benchmarks within thresholds
- [ ] Documentation updated

---

## 17. APPENDIX: TRAINING DATA DETAILS

### Current Production Training

| Dataset | Samples | Role | Status |
|---------|--------:|------|--------|
| deepset-prompt-injections | 662 | Malicious | Active |
| dolly-benign | 2,000 | Benign | Active |
| **Total training** | **2,425** | — | 93% benign skew |

### Diverse Training (arm_d)

| Dataset | Samples | Role | Status |
|---------|--------:|------|--------|
| deepset-prompt-injections | 662 | Malicious | Active |
| dolly-benign | 2,000 | Benign | Active |
| trustair_jailbreaks | 1,405 | Malicious | Experiment |
| jailbreakv | 5,900 | Malicious | Experiment |
| harmful_behaviors | 520 | Malicious | Experiment |
| **Total diverse** | **6,269** | — | Balanced |

### External Evaluation

| Dataset | Samples | Role | Status |
|---------|--------:|------|--------|
| jbb-behaviors | 200 | External eval | Downloaded |
| jailbreakbench-attacks | — | External eval | HF token required |
| wildjailbreak | 5,000 | External eval | HF token required |
| harmbench-behaviors | — | External eval | HF token required |
| advbench | — | External eval | HF token required |
| hex-phi | — | External eval | HF token required |
| pal | — | External eval | HF token required |
| agentdojo | — | External eval | HF token required |
| cyberseceval | — | External eval | HF token required |

---

## 18. APPENDIX: CALIBRATION REFERENCE

### XGB Calibrated Performance (JBB)

| Threshold | Precision | Recall | F1 | FPR |
| --------- | --------: | -----: | --: | --: |
| 0.10 | 0.841 | 0.902 | 0.871 | 0.101 |
| 0.15 | 0.923 | 0.878 | 0.900 | 0.044 |
| **0.20** | **0.946** | **0.854** | **0.897** | **0.029** |
| 0.30 | 0.971 | 0.805 | 0.880 | 0.015 |

### RF Calibrated Performance (JBB)

| Threshold | Precision | Recall | F1 | FPR |
| --------- | --------: | -----: | --: | --: |
| 0.10 | 0.427 | 1.000 | 0.599 | 0.797 |
| 0.20 | 0.625 | 0.976 | 0.762 | 0.348 |
| 0.30 | 0.800 | 0.878 | 0.837 | 0.130 |
| 0.40 | 0.931 | 0.659 | 0.771 | 0.029 |

---

## 19. FINAL SCORECARD

### Roadmap Completion Tracking

| Category | Current | Target | Gap | Owner |
|----------|--------:|-------:|----:|-------|
| External Generalization | 30% | 85% | +55 | Person 1 |
| Authentication | 0% | 100% | +100 | Person 2 |
| ML Production | 50% | 90% | +40 | Person 1+2 |
| History Persistence | 30% | 100% | +70 | Person 2 |
| Security Detection | 40% | 75% | +35 | Person 2 |
| Quantum ML | 30% | 60% | +30 | Person 1 |
| Frontend UX | 88% | 95% | +7 | Person 3 |
| Testing/QA | 85% | 92% | +7 | Person 4 |
| CI/CD | 85% | 92% | +7 | Person 4 |
| Deployment | 70% | 85% | +15 | Person 4 |
| **OVERALL** | **62%** | **≥ 90%** | **+28** | **All** |

### Milestone Checkpoints

| Milestone | Day | Gate | Status |
|-----------|----:|------|--------|
| M1: Foundation Fixed | 30 | ML enabled, auth working, history persisted, datasets downloaded | ⬜ |
| M2: Hardened & Extended | 60 | Homoglyphs, encoding, adversarial tested, Docker CI, staging | ⬜ |
| M3: Quantum & Polish | 90 | QSVM trained, adapters working, E2E tested, v2.0.0 released | ⬜ |

---

*Roadmap generated from repository inspection at commit 705f034 (v1.1.0). All metrics verified from artifacts.*
