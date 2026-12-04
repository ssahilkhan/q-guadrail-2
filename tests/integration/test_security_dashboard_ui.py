"""Security Dashboard: the ML / XGBoost posture indicators render what the backend reports.

Regression for UI-01: ``security.js`` read ``posture.enabled`` and ``posture.xgboost_available``
while the API nests them as ``posture.ml.enabled`` / ``posture.ml.xgboost_available``, so the page
always showed "ML Enabled: disabled" and "XGBoost Available: unavailable".

The real ``ui.js`` and ``security.js`` run under node with only the HTTP layer stubbed. One test
hands the renderer the genuine ``GET /api/v1/security/dashboard`` response, so the field names are
the backend's own, not invented here.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from httpx import AsyncClient

JS = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"
DASHBOARD_PATH = "/api/v1/security/dashboard"

pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed"),
    pytest.mark.usefixtures("in_memory_token_blocklist"),
]

# Loads the real ui.js and security.js. Only api.get is replaced (the network). Each case is
# {"mode": "ok"|"fail"|"pending", "payload": {...}}; the view is rendered into a fake element.
RENDER = r"""
global.window = {};
require(%(ui)s);
const QG = window.QG;
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
let current = null;
QG.api = {
  endpoints: { securityDashboard: "/api/v1/security/dashboard" },
  data: (p) => (p ? p.data : null),
  get: () => {
    if (current.mode === 'fail') return Promise.reject(new Error(current.message || 'boom'));
    if (current.mode === 'pending') return new Promise(() => {});
    return Promise.resolve({ success: true, data: current.payload });
  },
};
require(%(view)s);
(async () => {
  const out = [];
  for (const c of cases) {
    current = c;
    const el = { innerHTML: '', querySelector: () => null };
    const pending = QG.views.security.render(el);
    const loading = el.innerHTML;
    if (c.mode !== 'pending') await pending;
    out.push({ loading, html: el.innerHTML });
  }
  console.log(JSON.stringify(out));
})();
"""


def _render(cases: list[dict[str, Any]]) -> list[dict[str, str]]:
    script = RENDER % {
        "ui": json.dumps(str(JS / "ui.js")),
        "view": json.dumps(str(JS / "views" / "security.js")),
    }
    result = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def _kv(html: str, label: str) -> str:
    """Visible value of one key/value row in the rendered page."""
    match = re.search(
        r'<div class="kv-key">'
        + re.escape(label)
        + r'</div><div class="kv-value[^"]*">([^<]*)</div>',
        html,
    )
    assert match, f"row {label!r} not rendered"
    return match.group(1)


def _ml_pair(html: str) -> tuple[str, str]:
    return _kv(html, "ML Enabled"), _kv(html, "XGBoost Available")


def _case(ml: Any = "absent", **extra: Any) -> dict[str, Any]:
    posture: dict[str, Any] = {"environment": "test", "version": "2.0.0"}
    if ml != "absent":
        posture["ml"] = ml
    posture.update(extra)
    return {"mode": "ok", "payload": {"posture": posture}}


def test_ml_enabled_and_xgboost_available_are_reported() -> None:
    (out,) = _render([_case({"enabled": True, "xgboost_available": True})])
    assert _ml_pair(out["html"]) == ("enabled", "available")


def test_ml_disabled_is_reported_as_disabled() -> None:
    (out,) = _render([_case({"enabled": False, "xgboost_available": True})])
    assert _ml_pair(out["html"]) == ("disabled", "available")


def test_xgboost_unavailable_is_reported_as_unavailable() -> None:
    (out,) = _render([_case({"enabled": True, "xgboost_available": False})])
    assert _ml_pair(out["html"]) == ("enabled", "unavailable")


def test_both_off_is_reported_as_off() -> None:
    (out,) = _render([_case({"enabled": False, "xgboost_available": False})])
    assert _ml_pair(out["html"]) == ("disabled", "unavailable")


@pytest.mark.parametrize(
    "ml",
    [
        "absent",  # no posture.ml at all
        None,  # posture.ml is null
        {},  # fields missing
        {"enabled": None, "xgboost_available": None},  # null values
        {"enabled": "true", "xgboost_available": 1},  # not booleans: do not guess
        "enabled",  # wrong type for the whole object
    ],
)
def test_missing_null_or_malformed_values_are_unknown_never_success(ml: Any) -> None:
    (out,) = _render([_case(ml)])
    assert _ml_pair(out["html"]) == ("unknown", "unknown")


def test_flags_at_the_old_wrong_level_are_ignored() -> None:
    """The defect read posture.enabled; a stray top-level flag must not count as ML state."""
    (out,) = _render([_case("absent", enabled=True, xgboost_available=True)])
    assert _ml_pair(out["html"]) == ("unknown", "unknown")


def test_only_the_ml_rows_changed_other_posture_rows_still_render() -> None:
    (out,) = _render(
        [_case({"enabled": True, "xgboost_available": True}, jwt_algorithm="HS256", debug=False)]
    )
    assert _kv(out["html"], "JWT Algorithm") == "HS256"
    assert _kv(out["html"], "Debug Mode") == "disabled"
    assert _kv(out["html"], "Environment") == "test"


def test_loading_state_is_shown_while_the_request_is_pending() -> None:
    (out,) = _render([{"mode": "pending"}])
    assert "Loading security dashboard" in out["loading"]
    assert "ML Enabled" not in out["html"]  # nothing is invented while loading


def test_api_failure_shows_an_error_and_no_status_values() -> None:
    (out,) = _render([{"mode": "fail", "message": "Service unavailable"}])
    assert "error-state" in out["html"] and "Service unavailable" in out["html"]
    assert "Retry" in out["html"]
    assert "ML Enabled" not in out["html"] and "XGBoost Available" not in out["html"]


@pytest.mark.asyncio
async def test_rendered_status_matches_the_real_api_response(
    authorized_client: AsyncClient,
) -> None:
    response = await authorized_client.get(DASHBOARD_PATH)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    ml = data["posture"]["ml"]
    assert isinstance(ml["enabled"], bool) and isinstance(ml["xgboost_available"], bool)

    (out,) = _render([{"mode": "ok", "payload": data}])
    enabled, xgboost = _ml_pair(out["html"])
    assert enabled == ("enabled" if ml["enabled"] else "disabled")
    assert xgboost == ("available" if ml["xgboost_available"] else "unavailable")
