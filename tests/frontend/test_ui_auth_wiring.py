"""Frontend wiring tests for the Q-Guardian console UI.

These are static contract tests: they guard the *wiring* between the
dependency-free browser SPA (index.html + js/) and the authenticated
backend API. They run without a JS runtime and fail loudly if someone
reverts the auth integration (e.g. removes a <script> tag, drops the
QG.auth.headers() call, or deletes the login/refresh endpoint map).
"""

from __future__ import annotations

from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static"
JS_DIR = STATIC_DIR / "js"


def _read(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


def test_index_html_loads_auth_js_before_login_and_console() -> None:
    """auth.js must load before views/login.js and before console.js so the
    login view and the router/gate can rely on QG.auth at runtime."""
    html = _read("index.html")
    auth_pos = html.index('src="js/auth.js')
    login_pos = html.index('src="js/views/login.js')
    console_pos = html.index('src="js/console.js')
    assert auth_pos < login_pos < console_pos


def test_index_html_loads_each_script_once() -> None:
    """No script should be loaded twice; doubles would re-run IIFEs and
    clobber window.QG state."""
    html = _read("index.html")
    import re

    srcs = re.findall(r'src="(js/[^"]+)"', html)
    assert srcs, "expected at least one script tag"
    assert len(srcs) == len(set(srcs)), f"duplicate script: {srcs}"


def test_index_html_includes_login_view_script() -> None:
    html = _read("index.html")
    assert 'src="js/views/login.js' in html


def test_api_client_attaches_auth_headers() -> None:
    """The centralized API client must attach session credentials to every
    protected request via QG.auth.headers()."""
    api = (JS_DIR / "api.js").read_text(encoding="utf-8")
    assert "QG.auth.headers" in api
    assert "authHeaders" in api
    # Caller-supplied headers must win over session credentials.
    assert "headers[name]" in api
    assert "if (headers[name] === undefined)" in api


def test_api_client_defines_login_and_refresh_endpoints() -> None:
    api = (JS_DIR / "api.js").read_text(encoding="utf-8")
    assert 'login: "/api/v1/auth/login"' in api
    assert 'refresh: "/api/v1/auth/refresh"' in api


def test_api_client_marks_bootstrap_routes_public() -> None:
    """login/refresh are bootstrap routes: never inheriting stored session
    credentials and never starting the 401 refresh flow."""
    api = (JS_DIR / "api.js").read_text(encoding="utf-8")
    assert "PUBLIC_PATHS" in api
    assert '"/api/v1/auth/login"' in api
    assert '"/api/v1/auth/refresh"' in api


def test_api_client_401_handling_retries_once() -> None:
    """401 handling must be centralized and bounded (no infinite loops)."""
    api = (JS_DIR / "api.js").read_text(encoding="utf-8")
    assert "response.status === 401" in api
    assert "handleUnauthorized" in api
    assert "opts._retried" in api


def test_auth_js_exposes_bearer_and_api_key_headers() -> None:
    auth = (JS_DIR / "auth.js").read_text(encoding="utf-8")
    assert 'Authorization: "Bearer " + token' in auth
    assert '"X-API-Key": token' in auth


def test_auth_js_exposes_login_helper() -> None:
    auth = (JS_DIR / "auth.js").read_text(encoding="utf-8")
    assert "login: async function" in auth
    assert "QG.api.endpoints.login" in auth


def test_login_view_registers_and_posts_to_endpoint() -> None:
    login = (JS_DIR / "views" / "login.js").read_text(encoding="utf-8")
    assert "QG.views.login" in login
    assert "api.endpoints.login" in login
    # Credential probes must be bootstrap requests (public: true) so stale
    # session headers can never shadow the pasted credential.
    assert "public: true" in login


def test_console_implements_login_gate_and_hooks() -> None:
    console = (JS_DIR / "console.js").read_text(encoding="utf-8")
    assert "QG.auth.isAuthed()" in console
    assert "requireLogin" in console
    assert "onLogout" in console
    assert "QG.console.requireLogin" in console
    assert "QG.console.onLogout" in console


def test_package_data_ships_ui_static_assets() -> None:
    """The wheel/Docker build must include the console static assets."""
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8")
    assert 'q_guardian = ["ui/static/**"]' in text
