# Q-Guardian v2.0.0 — Mobile Responsive UI Validation

> **Status:** COMPLETE
> **Version:** 2.0.0
> **Date:** 2026-09-25
> **Scope:** Mobile-responsive polish of the validated web console — tablet and
> phone navigation (hamburger + off-canvas drawer), no horizontal page overflow,
> touch-friendly targets, stacked grids/forms, and zero desktop regression.

---

## 1. Executive Summary

The Q-Guardian console UI is now responsive across all four target viewports.
On tablet (768–1023px) and phone (<768px) the fixed sidebar becomes an
off-canvas drawer opened from a topbar hamburger button over a dimmed backdrop,
closing on route selection, backdrop tap and Escape, with body scroll locked
while open. Below 480px the user chip truncates, the status text collapses to
the live indicator dot, and dashboard stat grids stack to a single column.
Every table scrolls **inside** its `.table-wrap` container while the page itself
never scrolls horizontally — verified at every route on every viewport. Desktop
(≥1024px) rendering is byte-for-byte the original layout: sidebar retained,
hamburger hidden, grids/forms unchanged.

Changes landed only in UI static assets (`index.html`, `console.css`,
`console.js`, `views/reports.js`); the backend, ML pipeline, auth, MongoDB,
Docker configuration and quantum layer were not modified. The API image was
rebuilt solely to bake the updated static assets, and the full automated test
regression was re-run.

---

## 2. Objective

Polish the already-validated Q-Guardian console for real phones and tablets
while preserving the validated desktop experience:

- Console usable at 1440×900, 768×1024, 390×844 and 360×800 with no
  horizontal page scroll, no clipped or overlapping controls, and no JS errors.
- Navigation on small screens via a hamburger-triggered drawer; logout stays
  reachable in the topbar.
- Tables continue to scroll within table containers; wide content never
  pushes the page sideways.
- Forms, modals, typography and touch targets refined for touch input
  (40px controls below 1024px).
- Strictly UI-only work: no scan decisions, ML scores, rule results, auth,
  API responses, MongoDB, quantum, training, benchmark or report behavior was
  changed.

---

## 3. Changes

| File | Change |
| --- | --- |
| `src/q_guardian/ui/static/index.html` | Added `#menuBtn` hamburger (topbar, first child); added `#navBackdrop` overlay; version cache-bumps: `console.css?v=3`, `reports.js?v=4`, `console.js?v=4`. |
| `src/q_guardian/ui/static/css/console.css` | Rewrote the `≤1024px` block: sidebar → fixed off-canvas drawer (`transform`, `visibility`, z-index 40) instead of the cramped horizontal-wrap nav; backdrop overlay (z-index 35, opacity transition); `body.nav-open { overflow: hidden }` scroll lock; `.row.grid { display: grid }` so form field rows collapse to one column; `.menu-btn`/`#menuBtn` visibility; breadcrumbs `flex:1; min-width:0`. Added `≤767px` (mobile) and `≤480px` (small) blocks: content padding, stacked `.page-head`/cards, `max` iOS-zoom input font (16px), `.kv-grid` 1 column, `.btn`/`.chip`/`.tab` 40px touch targets, `.grid-4` single column, `.data-table` 8px cells + `overflow-wrap:anywhere`, footer stacking. Added `.grid-wide` class (replaces an inline span hack). |
| `src/q_guardian/ui/static/js/console.js` | `initMobileNav()`: hamburger toggle, backdrop close, Escape close, nav-item click closes drawer (event delegation), `hashchange` close, resize ≥1024 resets; `aria-expanded` kept in sync; wired into `boot()`. No router/auth logic touched. |
| `src/q_guardian/ui/static/js/views/reports.js` | Replaced inline `style="grid-column: span 2;"` with `class="field grid-wide"` so the Source-id field spans 2/3 on desktop (unchanged) and stacks full-width once its 3-column `.row.grid` collapses to 1 column on tablet/phone (the inline style was inert in the flex-cell and would have overflowed once the grid collapsed). |
| `src/q_guardian/ui/static/css/console.css` (menu specificity) | `button.menu-btn` selector + `#menuBtn` inside the media query so the `.btn` `display: inline-flex` rule (which appears later in the stylesheet) cannot re-show the hamburger on desktop. |

No backend, ML, auth, Mongo, Docker-compose, rule-engine, quantum, training,
benchmark or analysis code was changed. The API image was rebuilt
(`docker compose build api`) only to package the updated static assets.

---

## 4. Responsive Strategy

- **Breakpoints.** Desktop ≥1024px (existing sidebar layout, unchanged);
  tablet 768–1023px and mobile <768px (drawer + hamburger); small <480px
  (stat grids stack, chip truncation, status text collapses).
- **Navigation.** Replaces the old tablet behavior (sidebar converted to a
  horizontal flex-wrap nav that wrapped ~19 items into many rows) with a
  professional off-canvas drawer: fixed sidebar translateX(-100%) →
  0 with `visibility` transition, `#navBackdrop` overlay, `body.nav-open`
  scroll lock, and close on nav click / backdrop / Escape / route change.
- **Layout.** All grids already use `minmax(0, 1fr)`; the 1-column collapse is
  inherited and extended to `.row.grid` form rows via `display: grid`.
  `.table-wrap` (every table helper output) and `pre.code-block` remain the
  only horizontal scrollers.
- **Safety net.** `.data-table td.cell-mono { overflow-wrap:anywhere }`,
  `word-break` on `.kv-value`, and `max-width` on `.user-chip`/`.sys-status`
  guarantee long IDs never blow the page width on small screens.
- **Touch.** Buttons, chips, tabs and nav items target ≥40px / generous
  padding below 1024px; text inputs use 16px to prevent iOS focus zoom.
- **No hacks.** Pure CSS Grid/Flexbox, existing design tokens, no
  `!important`, no duplicated media-query blocks, no JS-driven layout, no
  viewport munging beyond the first-party viewport meta.

---

## 5. Views Tested

All 19 application routes were exercised under browser automation at
multiple sizes: Dashboard, Scanner, Detection + Detection Report (detail),
Pipeline, Rules, Models, Quantum, Datasets, Training, Security Scans +
Scan Detail (`#/scans/:id`), Analytics, Reports, Settings, Evaluation,
Benchmarks, Audit, Observability, Configuration, Documentation, plus Login.

---

## 6. Viewports Tested

Chrome headless device-emulation (CSS-pixel viewports, touch emulation):

| Viewport | Breaks | Result |
| --- | --- | --- |
| 1440×900 | Desktop ≥1024 | Clean. Hamburger hidden, sidebar fixed, all grids/forms inline, full journey green, 0 overflow, 0 JS errors, 0 4xx/5xx. |
| 768×1024 | Tablet 768–1023 | Clean. Hamburger shown, drawer + backdrop work, fields stack, page fits 768px, per-page 0 overflow, 0 JS errors. |
| 390×844 | Mobile <768 | Clean. Drawer open/close verified, scanner form + scan, Detection 20 rows, report page, observability — 0 overflow, 0 JS errors, logout 40px. |
| 360×800 | Mobile <768 / small | Clean. Same journey; breadcrumbs truncate, no clipping, no overlap, 0 overflow, 0 JS errors. |

`window.innerWidth` confirmed equal to each emulated width on every pass.

---

## 7. Mobile Journey

The full critical path was driven through the real UI at every mobile
viewport (and desktop):

1. Load console → login form renders (redirect guard intact).
2. Sign in as `auditA_0924222440` → lands on Dashboard (Security Posture,
   7 stat cards present).
3. Hamburger opens drawer (`sidebar.open` + backdrop + `body.nav-open` all
   asserted); nav-item click navigates to Scanner **and** closes the drawer;
   backdrop tap closes it; Escape closes it.
4. Scanner → paste injection prompt → Run Analysis → verdict banner renders
   with a real decision, no "Running…" stuck state.
5. Detection history → 20 rows rendered from persisted history.
6. First row's link → full Detection Report (`#/detection/:id`).
7. Observability → per-route table + scan-decision bars render.
8. Logout is visible/in-viewport in the topbar at every size → logout works
   and returns to the login form.

---

## 8. Desktop Regression

Re-verified at 1440×900 on the same journey: hamburger computed display is
`none`, `.app-shell` stays `sidebar + workspace`, grid-2/3/4 layouts and the
Reports `grid-grid-3` form row are unchanged, tables render full width,
login/logout/scan/detection/observability all green, 0 JS exceptions, 0
HTTP 4xx/5xx beyond the pre-existing unauthenticated `/system/version` 401
that occurs at boot before sign-in (also present on the frozen baseline).

---

## 9. Tests

```
pytest tests/ -c pytest-ci.ini
Result: 3546 passed, 1 failed, 3 warnings (176s)
```

The single failure is `test_product_api.py::TestAnalyticsEndpoints::
test_summary_over_persisted_artifacts` — a **pre-existing timezone-boundary
flake, unrelated to this UI-only change**. It asserts
`data["timeline"][-1]["date"] == date.today().isoformat()`: the analytics
summary anchors the 14-day timeline to the container/UTC clock while the test
compares the host-local calendar date. In the current early-morning window the
host-local date (2026-09-25) is one day ahead of container UTC (2026-09-24),
so the assert fails. It passes whenever local and UTC dates align (the frozen
baseline full run earlier reported 3547 passed under aligned clocks). No
backend or analytics code was modified by this task.

---

## 10. JavaScript

- `node --check src/q_guardian/ui/static/js/console.js` — **OK**.
- `node --check src/q_guardian/ui/static/js/views/reports.js` — **OK**.
- Browser sessions collected **0** `Runtime.exceptionThrown` events across all
  viewports and all routes combined.

---

## 11. Browser

Headless Chrome (`--headless=new`) via the CDP protocol against the live
Docker stack at `http://localhost:8000/ui/`, devices emulated with
`Emulation.setDeviceMetricsOverride` (touch on, mobile on). Per-viewport and
per-route assertions covered:

- `document.documentElement.scrollWidth <= clientWidth + 1` (page never
  scrolls horizontally) — all routes, all viewports.
- Only `.table-wrap` / `pre.code-block` nodes carry internal horizontal
  scroll (`scrollWidth > clientWidth`), proving tables scroll **inside**
  their containers while the page stays fixed width.
- Drawer open/close semantics; responsive menu visibility toggling;
  40px touch targets below 1024px (logout verified at 40px on tablet/phone).
- Reports form: desktop flex row preserved (Kind 97px + Source 190px inline),
  tablet/phone stacked full-width (694px / 302px) with zero overflow.

---

## 12. Remaining UI Limitations

- The `#/login` screen shows the empty sidebar chrome (hamburger + drawer) on
  mobile before authentication; the drawer is inert for guests because the
  route guard redirects every selection to the login view. Cosmetic only.
- `versionInfo` in the drawer footer reports the app name alone when the
  unauthenticated `/system/version` probe is rejected at boot (fallback
  string); this predates the responsive change and is outside the UI-scope.
- The analytics timeline assertion (see §9) surfaces a host-UTC clock skew in
  the test environment; the console itself assumes a single timezone for
  artifact timestamps.
- No touch-swipe gesture on the drawer (tap targets / buttons / backdrop /
  Escape are the supported affordances); no reduced-motion preferences are
  respected for the drawer transition.

---

*Validation artifacts: `qg-v2-responsive-journey.js`, `qg-v2-responsive-sweep2.js`,
`qg-v2-reports-probe.js` (CDP harnesses, temp). Changes remain uncommitted on
branch `feature/auth-middleware-wiring`.*