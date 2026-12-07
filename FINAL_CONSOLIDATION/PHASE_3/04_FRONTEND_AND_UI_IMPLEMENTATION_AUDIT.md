# Phase 3 — 04 Frontend and UI Implementation Audit

Status: COMPLETE (read-only). Frontend inspected under `src/q_guardian/ui/static/`.

## 1. Architecture

- Vanilla JS single-page app, **no bundler/module loader**. One shell `index.html` with `#appView`, sidebar, breadcrumbs, toast; scripts loaded in fixed order (core, then 28 views, then console).
- Hash router in `console.js` (`#/view`, `#/detection/:id`, `#/training/:id`, `#/scans/:id`), resolving `QG.views[id]`; JS-defined NAV array.
- Served by `create_app()` at `/ui` via `StaticFiles(html=True)` (`api/app.py:230-241`).
- Size: 36 static files; core JS `api.js` 10.2 KB, `auth.js` 5.4 KB, `ui.js` 45 KB, `console.js` 21.4 KB, `analytics.js` 19.8 KB; 28 views ~318.7 KB; `console.css` 35.5 KB.

## 2. Authentication/token handling

- Session stored in `sessionStorage`: `qg.access`, `qg.refresh`, `qg.kind`, `qg.user` (`auth.js:12-37`).
- Kinds: JWT bearer (`Authorization: Bearer`) or pasted API key (`X-API-Key`) (`auth.js:101-109`).
- Login posts `/api/v1/auth/login`, stores `data.tokens.access` (`auth.js:52-71`). Register and pasted-credential probe also supported (`login.js:150-227`).
- `api.request()` injects auth headers for non-public requests; on 401 performs one refresh via `/api/v1/auth/refresh`, then clears session and routes to login on failure (`api.js:70-147`, `auth.js:111-147`).
- Router guard redirects unauthenticated users to `#/login?next=...` (`console.js:306-357, 431-450`).
- API-key one-time secret is shown only in memory and never persisted (`api_keys.js:6-14, 96-104`).

## 3. View → endpoint coverage

All 28 views call endpoints that **exist** (cross-checked against report 03). Routes: dashboard, scanner, detection, threats, historical, pipeline, rules, models, quantum, quantum_intelligence, ibm_quantum_dashboard, datasets, training, scans, scan_history, analytics, reports, settings, api_keys, evaluation, benchmarks, audit, observability, configuration, documentation, login, security, inference_panels (shared renderer). No fetch targets a missing route.

Notable: `views/security.js` is backed by `GET /api/v1/security/dashboard`; `views/audit.js` is composed from summary/config/analysis (no dedicated audit endpoint); `evaluation`/`benchmarks` read `GET /console/research`; `historical` reads `GET /analysis?limit=200`.

## 4. IBM Quantum dashboard (the primary hardware UI)

Wired to all major IBM endpoints:
- Credentials save (`POST /ibm-quantum/credentials/save`), test-connection, discover-backends, submit-circuit, job-status, job-result, experiment-history.
- `job-cancel` endpoint exists but **no UI control** calls it.
- Backend discovery populates a backend select and enables Execute; job-status polls every 3s up to 30 times; job-result renders a histogram.
- "Custom circuit" option is labeled custom but silently falls back to the Bell circuit — not user-editable.
- Token input is `type=password`; token never rendered.

## 5. Defects and mismatches (verified statically)

1. **`U.flashMessage` is undefined.** `ui.js` exports `U.toast` (`ui.js:528-538, 1123`) but `ibm_quantum_dashboard.js` calls `U.flashMessage` at lines 139, 154, 334, 339, 348, 365, 428, 433, 444. These feedback paths will throw at runtime (the backend action may still succeed, but the UI error/success handler fails). Other views correctly use `U.toast`.
2. **IBM circuit gate mismatch.** The UI submits gate dicts that include `{"type":"measure", ...}` (e.g. `ibm_quantum_dashboard.js:377-409`), but the backend converter `_dict_to_quantum_circuit` (`quantum/backends/qiskit_backend.py:85-267`) supports only `h,x,y,z,rx,ry,rz,cx,cz,swap,cswap,amplitude_init` plus a separate `measurements` list. A `measure` gate raises `InvalidCircuitError("Unsupported gate: 'measure'")` → HTTP 400. So the dashboard's Bell/simple submissions fail before reaching hardware.
3. **Quantum Intelligence demo form binding is suspicious** (`quantum_intelligence.js:545-600`): it listens for a `quantum_intelligence_rendered` event but dispatches that event from inside the same handler, while `render()` never dispatches it; the demo form listeners may never attach (uncertain without runtime).
4. **Observability polling has no cleanup hook** (`observability.js:166-178`) — possible `setInterval` leak on navigation; only `api_keys.js` sets `_viewCleanup`.
5. `selectedBackend?.name` optional chaining (`:328`) is fine in modern browsers but inconsistent with the otherwise ES5 style.
6. `documentation.js` embeds a hardcoded endpoint catalog (`:14-31, 72-100`) that can drift from the backend.

No TODO/FIXME markers were found in the UI JS. No mock/fabricated scan data was found; `security.js` and `dashboard.js` explicitly note real backend data. `quantum_intelligence.js` contains static research-metric tables explicitly labeled as static/Phase-3 verification (not live).

## 6. Root scratch scripts

The 25 root `fix_*.py` and 13 `test_*.js` scripts all target a historical extra-parenthesis bug around the `#ibm-job-monitor` ternary in `ibm_quantum_dashboard.js`. The current on-disk code (`:258-262`) is already balanced; the scripts are dead and not referenced by packaging/CI.

## 7. Assessment

The UI is broad and wired to a real backend with no fabricated live data. However, the IBM hardware experience is **not functional end-to-end** due to (a) the `measure` gate vs converter mismatch and (b) the undefined `U.flashMessage`. These are presentation/integration defects, not evidence of hardware execution. The rest of the console (scan, history, analytics, datasets, training, reports, API keys, security) is substantially implemented against existing endpoints.

Evidence: `frontend_component_inventory.csv`.
