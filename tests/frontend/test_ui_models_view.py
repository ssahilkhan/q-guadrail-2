"""Models view: configuration, artifact, registration, loaded runtime, providers and last execution
are shown as independent facts, and a failed or malformed response is never shown as zero models.

The view is run for real under node (see ``ui_harness``) against payloads shaped like
``GET /api/v1/console/models``. ``tests/integration/test_ml_status_semantics.py`` pins that shape
on the backend side.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from .ui_harness import failure, ok, requires_node, run_view

pytestmark = requires_node

MODELS = "/api/v1/console/models"

PROVIDERS = [
    {"provider_id": "rule-engine", "provider_type": "classical", "weight": 0.25, "state": "active"},
    {"provider_id": "xgboost", "provider_type": "classical", "weight": 0.75, "state": "active"},
]
ARTIFACT = {
    "label": "training_xgboost_fix/model",
    "size_bytes": 1571304,
    "integrity_sidecar_present": True,
    "trained_with_quantum": False,
    "referenced_by_registered_detector": True,
}


def _runtime(state: str, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name": "hybrid-evaluator",
        "artifact": "training_xgboost_fix/model",
        "state": state,
        "reason_code": "",
        "threshold": 0.5,
        "providers": PROVIDERS if state == "loaded" else [],
        "quantum": {"state": "absent"} if state == "loaded" else None,
        "last_execution": None,
    }
    return {**base, **extra}


def _ml(**overrides: Any) -> dict[str, Any]:
    ml: dict[str, Any] = {
        "config": {"enabled": True},
        "registration_failure_reason": None,
        "active": True,
        "detector_count": 1,
        "classifier_count": 0,
        "total_models": 0,
        "loaded_models": 0,
        "models": [],
        "artifacts": [ARTIFACT],
        "registered": [{"name": "hybrid-evaluator", "kind": "detector"}],
        "runtime": [_runtime("loaded")],
        "active_providers": ["rule-engine", "xgboost"],
    }
    return {**ml, **overrides}


def _render(ml: Any, **scenario: Any) -> dict[str, Any]:
    data = {"ml": ml, "quantum": {}} if ml is not None else {"quantum": {}}
    return run_view("models", {"view": "models", "routes": {MODELS: ok(data)}, **scenario})


def _html(ml: Any) -> str:
    html: str = _render(ml)["frames"][0]["html"]
    return html


def _stat(html: str, label: str) -> tuple[str, str]:
    match = re.search(
        r'<span class="stat-label">(?:<span[^>]*></span>)?'
        + re.escape(label)
        + r'</span><span class="stat-value">([^<]*)</span>'
        + r'(?:<span class="stat-foot">([^<]*)</span>)?',
        html,
    )
    assert match, f"stat card {label!r} not rendered"
    return match.group(1), match.group(2) or ""


def _kv(html: str, label: str) -> str:
    match = re.search(
        r'<div class="kv-key">'
        + re.escape(label)
        + r'</div><div class="kv-value[^"]*">(.*?)</div></div>',
        html,
        flags=re.S,
    )
    assert match, f"row {label!r} not rendered"
    return re.sub(r"<[^>]+>", "", match.group(1)).strip()


def _errors(html: str) -> list[str]:
    return re.findall(r'data-error-kind="([^"]+)"', html)


# ------------------------------------------------------------------ independent facts


def test_everything_present_and_running_is_reported_as_such() -> None:
    last = {
        "status": "ok",
        "reason_code": "",
        "at": "2026-01-02T03:04:05+00:00",
        "providers_ran": ["rule-engine", "xgboost"],
        "providers_excluded": [],
        "requested_mode": None,
    }
    html = _html(_ml(runtime=[_runtime("loaded", last_execution=last)]))

    assert _kv(html, "ML enabled in configuration") == "enabled"
    assert _kv(html, "Registration failure") == "none"
    assert _kv(html, "Scans run ML now") == "yes"
    assert _stat(html, "Registered")[0] == "1"
    assert _stat(html, "Loaded runtime models") == ("1 / 1", "loaded / registered")
    assert _stat(html, "Active providers")[0] == "2"
    assert re.search(r'badge-success">ok</span>', html)  # last execution
    assert "never run" not in html
    assert html.count(">active</td>") == 2  # per-provider state column


def test_registered_but_not_loaded_is_not_running() -> None:
    html = _html(
        _ml(active=False, runtime=[_runtime("not_loaded")], active_providers=[], artifacts=[])
    )

    assert _kv(html, "Scans run ML now") == "no"
    assert _stat(html, "Registered")[0] == "1"
    assert _stat(html, "Loaded runtime models") == ("0 / 1", "loaded / registered")
    assert _stat(html, "Active providers")[0] == "0"
    assert "never run" in html  # nothing has executed, and the page says so
    assert "No provider is active." in html
    assert "No model bundle found on disk." in html  # on-disk is its own fact


def test_artifact_on_disk_that_nothing_registered_is_not_reported_as_registered() -> None:
    html = _html(
        _ml(
            active=False,
            registered=[],
            runtime=[],
            active_providers=[],
            artifacts=[{**ARTIFACT, "referenced_by_registered_detector": False}],
        )
    )

    assert _stat(html, "Artifacts on disk")[0] == "1"
    assert _stat(html, "Registered")[0] == "0"
    assert _stat(html, "Active providers")[0] == "0"
    assert _kv(html, "Scans run ML now") == "no"


def test_disabled_config_with_a_loaded_model_keeps_each_fact_separate() -> None:
    html = _html(_ml(config={"enabled": False}, active=False))

    assert _kv(html, "ML enabled in configuration") == "disabled"
    assert _kv(html, "Scans run ML now") == "no"
    assert _stat(html, "Registered")[0] == "1"  # still registered
    assert _stat(html, "Loaded runtime models")[0] == "1 / 1"  # still loaded
    assert "ML is disabled by configuration: these providers are loaded" in html


def test_disabled_with_nothing_registered_says_it_is_disabled() -> None:
    html = _html(
        _ml(
            config={"enabled": False},
            active=False,
            registered=[],
            runtime=[],
            active_providers=[],
        )
    )

    assert "Nothing is registered: ML is disabled by configuration." in html


def test_enabled_but_registration_failed_shows_the_reason_code() -> None:
    html = _html(
        _ml(
            active=False,
            registered=[],
            runtime=[],
            active_providers=[],
            registration_failure_reason="ml_model_not_found",
        )
    )

    assert _kv(html, "Registration failure") == "ml_model_not_found"
    assert "ML is enabled but could not be set up (ml_model_not_found)" in html
    assert _kv(html, "ML enabled in configuration") == "enabled"


def test_unavailable_detector_and_its_last_execution_are_shown() -> None:
    last = {
        "status": "unavailable",
        "reason_code": "ml_model_not_found",
        "at": "2026-01-02T03:04:05+00:00",
        "providers_ran": [],
        "providers_excluded": [],
        "requested_mode": None,
    }
    html = _html(
        _ml(
            active=False,
            active_providers=[],
            runtime=[
                _runtime("unavailable", reason_code="ml_model_not_found", last_execution=last)
            ],
        )
    )

    assert re.search(r'badge-block">unavailable</span>', html)
    assert html.count("ml_model_not_found") >= 2  # runtime reason and last-execution reason
    assert _stat(html, "Loaded runtime models")[0] == "0 / 1"


def test_a_partial_last_execution_is_not_reported_as_ok() -> None:
    last = {
        "status": "partial",
        "reason_code": "",
        "at": "2026-01-02T03:04:05+00:00",
        "providers_ran": ["rule-engine"],
        "providers_excluded": ["xgboost"],
        "requested_mode": "ml",
    }
    html = _html(_ml(runtime=[_runtime("loaded", last_execution=last)]))

    assert re.search(r'badge-warn">partial</span>', html)
    assert re.search(r'badge-success">ok</span>', html) is None


def test_flags_the_backend_did_not_send_are_unknown_never_guessed() -> None:
    ml = _ml()
    for key in ("config", "active", "registration_failure_reason"):
        del ml[key]
    html = _html(ml)

    assert _kv(html, "ML enabled in configuration") == "unknown"
    assert _kv(html, "Scans run ML now") == "unknown"
    assert "disabled by configuration" not in html


@pytest.mark.parametrize("config", [{"enabled": "true"}, {"enabled": None}, {}, None, "on"])
def test_a_non_boolean_enabled_flag_is_unknown(config: Any) -> None:
    html = _html(_ml(config=config, active="yes"))

    assert _kv(html, "ML enabled in configuration") == "unknown"
    assert _kv(html, "Scans run ML now") == "unknown"


# ------------------------------------------------------------------ request outcomes


def test_loading_state_is_shown_while_the_request_is_pending() -> None:
    frame = run_view("models", {"view": "models", "routes": {MODELS: {"hang": True}}})["frames"][0]

    assert frame["status"] == "pending"
    assert "Loading model status" in frame["loading"]


@pytest.mark.parametrize(
    ("response", "kind", "heading", "retry"),
    [
        (failure(401, "Not authenticated"), "unauthenticated", "Session expired (HTTP 401)", False),
        (failure(403, "Forbidden"), "forbidden", "Permission denied (HTTP 403)", False),
        (failure(500, "boom"), "server", "Server error (HTTP 500)", True),
        ({"network": True}, "network", "API unreachable", True),
    ],
)
def test_a_failed_request_is_an_error_and_never_zero_models(
    response: dict[str, Any], kind: str, heading: str, retry: bool
) -> None:
    html = run_view(
        "models",
        {
            "view": "models",
            "routes": {
                MODELS: response,
                "POST /api/v1/auth/refresh": failure(401, "Invalid refresh token"),
            },
        },
    )["frames"][0]["html"]

    assert _errors(html) == [kind]
    assert f"Could not load model status: {heading}" in html
    assert ('data-retry="models"' in html) is retry
    assert "Registered" not in html and "Active providers" not in html  # no invented counts


def test_a_response_without_an_ml_object_is_a_failure_not_an_empty_page() -> None:
    html = _render(None)["frames"][0]["html"]

    assert "The server returned an unexpected response." in html
    assert "Registered" not in html


def test_retry_after_a_server_error_recovers() -> None:
    outcome = run_view(
        "models",
        {
            "view": "models",
            "routes": {MODELS: [failure(500, "boom"), ok({"ml": _ml(), "quantum": {}})]},
            "steps": [{"click": {"attr": "data-retry", "value": "models"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _errors(before) == ["server"]
    assert _errors(after) == []
    assert _kv(after, "Scans run ML now") == "yes"
    assert outcome["calls"].count(f"GET {MODELS}") == 2
