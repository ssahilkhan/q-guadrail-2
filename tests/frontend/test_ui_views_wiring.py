"""Frontend wiring tests for the Analytics and Observability views.

Static contract tests (no JS runtime): they guard the wiring between the
dependency-free browser SPA (index.html + js/) and the backend API for the
two views added on top of the authenticated console core.

Guards:
- index.html loads analytics.js before views/analytics.js and includes the
  observability view script (exactly once, none duplicated).
- api.js maps the observability endpoint and the health/status endpoints the
  dashboard service-health section consumes.
- console.js registers Analytics + Observability in the navigation (with
  icons) and invokes the per-view cleanup hook before swapping views.
- ui.js exposes the dependency-free U.chart helpers and the extra
  statusBadge keys used by the service-health cards.
- dashboard.js probes /health and /system/status for the service-health view.
- observability.js registers a _viewCleanup handler so its polling interval
  cannot leak across navigations.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static"
JS_DIR = STATIC_DIR / "js"


def _read(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


def _read_js(name: str) -> str:
    return (JS_DIR / name).read_text(encoding="utf-8")


def _srcs(html: str) -> list[str]:
    return [src.split("?")[0] for src in re.findall(r'src="(js/[^"]+)"', html)]


# ---- Analytics module -------------------------------------------------------


def test_analytics_module_loads_before_analytics_view() -> None:
    html = _read("index.html")
    srcs = _srcs(html)
    assert "js/analytics.js" in srcs
    assert "js/views/analytics.js" in srcs
    assert srcs.index("js/analytics.js") < srcs.index("js/views/analytics.js")
    assert srcs.index("js/views/analytics.js") < srcs.index("js/console.js")


def test_analytics_module_is_isomorphic_umd() -> None:
    """The analytics module must stay browser+Node compatible (module.exports
    for the dependency-free Node tests, window.QG.analytics in the browser)."""
    text = _read_js("analytics.js")
    assert "module.exports" in text
    assert "root.QG.analytics" in text
    assert 'require("../../src/q_guardian/ui/static/js/analytics.js")' not in text


def test_analytics_view_consumes_bounded_history_endpoint() -> None:
    text = _read_js("views/historical_analytics.js")
    assert "api.endpoints.analysis" in text
    assert "limit=200" in text  # bounded session history from the backend
    assert "GET /api/v1/analysis" in text  # honestly labels the data source


def test_chart_helpers_exposed_by_ui() -> None:
    text = _read_js("ui.js")
    assert "U.chart" in text
    for helper in ("bars", "line", "horizBars"):
        assert "U.chart" in text and helper in text
    assert ".chart-bar" in _read("css/console.css")


# ---- Observability ----------------------------------------------------------


def test_observability_view_loaded_and_wired() -> None:
    html = _read("index.html")
    srcs = _srcs(html)
    assert "js/views/observability.js" in srcs
    assert len([s for s in srcs if s == "js/views/observability.js"]) == 1
    # loaded before the router script so QG.views.observability exists at boot
    assert srcs.index("js/views/observability.js") < srcs.index("js/console.js")


def test_api_client_exposes_observability_endpoint() -> None:
    text = _read_js("api.js")
    assert "observability" in text
    assert "/api/v1/console/observability" in text


def test_console_nav_registers_analytics_and_observability() -> None:
    text = _read_js("console.js")
    assert 'id: "analytics"' in text
    assert 'id: "observability"' in text
    assert "ICONS.analytics" in text and "ICONS.observability" in text
    assert 'label: "Analytics"' in text
    assert 'label: "Observability"' in text


def test_router_invokes_view_cleanup_before_swapping_views() -> None:
    """Navigating away must stop per-view polling timers/listeners."""
    text = _read_js("console.js")
    assert "_viewCleanup" in text
    assert text.index("_viewCleanup") < text.index("resolved.view.render")


def test_observability_view_registers_cleanup_for_its_interval() -> None:
    text = _read_js("views/observability.js")
    assert "setInterval" in text
    assert "clearInterval" in text
    assert "el._viewCleanup" in text


# ---- Dashboard service health ----------------------------------------------


def test_dashboard_probes_health_and_system_status() -> None:
    text = _read_js("views/dashboard.js")
    assert "api.endpoints.health" in text
    assert "api.endpoints.status" in text
    assert 'id="dashboardScanForm"' in text  # quick-scan retained


def test_dashboard_surfaces_status_mismatch() -> None:
    """The previous /system/status vs /health inconsistency must not be hidden."""
    text = _read_js("views/dashboard.js")
    assert "MISMATCH" in text


def test_status_badge_map_covers_service_health_states() -> None:
    text = _read_js("ui.js")
    for key in ("unhealthy", "unavailable", "connected", "not_configured"):
        assert key in text
    assert 'unhealthy: "block"' in text
    assert 'unavailable: "block"' in text
    assert 'connected: "success"' in text
    assert 'not_configured: "low"' in text


# ---- Responsive CSS ----------------------------------------------------------


def test_responsive_breakpoints_and_chart_styles_present() -> None:
    css = _read("css/console.css")
    assert "@media (max-width: 768px)" in css
    assert "@media (max-width: 480px)" in css
    for cls in (
        ".chart-figure",
        ".chart-line",
        ".chart-dot",
        ".analytics-timeline",
        ".pagination-note",
    ):
        assert cls in css


# ---- Two Analytics views on separate routes ---------------------------------
# The console has two different analytics features: the cross-dataset Analytics view
# (`#/analytics`, js/views/analytics.js) and the Historical Analytics view built from the live
# scan history (`#/historical`, js/views/historical_analytics.js). They must stay distinct.


def test_historical_analytics_view_is_loaded_in_order() -> None:
    srcs = _srcs(_read("index.html"))
    assert srcs.count("js/views/historical_analytics.js") == 1
    assert srcs.count("js/views/analytics.js") == 1
    assert srcs.index("js/analytics.js") < srcs.index("js/views/historical_analytics.js")
    assert srcs.index("js/views/historical_analytics.js") < srcs.index("js/console.js")


def test_the_two_analytics_views_register_different_routes() -> None:
    historical = _read_js("views/historical_analytics.js")
    cross = _read_js("views/analytics.js")
    assert "QG.views.historical = {" in historical
    assert "QG.views.analytics" not in historical
    assert "QG.views.analytics = {" in cross
    assert "QG.views.historical" not in cross
    # the historical view navigates only within its own route
    assert '"#/historical"' in historical and '"#/analytics"' not in historical


def test_navigation_has_both_analytics_entries_with_unique_ids() -> None:
    text = _read_js("console.js")
    ids = re.findall(r'\{ id: "([a-z_]+)", label:', text)
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicates, f"duplicate navigation ids: {duplicates}"
    assert 'id: "analytics", label: "Analytics"' in text
    assert 'id: "historical", label: "Historical Analytics"' in text
    assert "ICONS.historical" in text


def test_dashboard_keeps_quick_scan_and_service_health() -> None:
    text = _read_js("views/dashboard.js")
    assert 'id="dashboardScanForm"' in text and "api.endpoints.scan" in text
    assert "renderHealthSection(health, statusData)" in text


def test_only_one_logout_button_id_in_the_console_shell() -> None:
    """The sidebar and topbar buttons once shared an id; the topbar one is the only one."""
    assert _read("index.html").count('id="logoutBtn"') == 0
    assert _read_js("console.js").count('id="logoutBtn"') == 1
