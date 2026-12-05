"""Settings and Datasets: a failed request is shown as a failure, never as "no data".

Both views used to wrap every request in ``try/except -> {data: []}``, so a 401, a 403, a 500 or a
dead network all rendered as an empty workspace with zero counts. These tests run the real views
(plus the real ``ui.js``/``api.js``/``auth.js``) under node against a scripted server and check each
outcome the operator can meet: populated, genuinely empty, 401, 403, 500, network failure, partial
failure (one independent request failing while the others succeed) and retry.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from .ui_harness import SIGNED_IN, failure, ok, requires_node, run_view

pytestmark = requires_node

DATASETS = "/api/v1/datasets"
AUTH_STATUS = "/api/v1/datasets/auth-status"
PREPARED = "/api/v1/datasets/prepared"
REPORTS = "/api/v1/reports"
TRAINING = "/api/v1/training"
REFRESH = "POST /api/v1/auth/refresh"

AUTH = {
    "provider": "huggingface",
    "token_env_var": "HF_TOKEN",
    "token_configured": True,
    "token_format_valid": True,
    "message": "Token configured",
}
PREPARED_ENTRY = {
    "id": "prep-001",
    "kind": "training_pool",
    "dataset_ids": ["cicids2017"],
    "pools": {"train": {"samples": 120}, "test": {"samples": 30}},
    "generated_at": "2026-01-02T03:04:05Z",
}
CATALOG = [
    {
        "dataset_id": "cicids2017",
        "name": "CIC-IDS2017",
        "source_type": "huggingface",
        "requires_token": False,
        "max_samples": 5000,
        "groups": ["network"],
        "access": {"access_type": "public", "is_accessible": True, "requires_token": False},
    },
    {
        "dataset_id": "gated-set",
        "name": "Gated Set",
        "source_type": "huggingface",
        "requires_token": True,
        "max_samples": None,
        "groups": [],
        "access": {"access_type": "gated", "is_accessible": False, "requires_token": True},
    },
]
JOB = {
    "job_id": "job-42",
    "kind": "dataset_prepare",
    "label": "cicids2017",
    "status": "queued",
    "created_at": "2026-01-02T03:04:05Z",
    "output_dir": "artifacts/prepared/cicids2017",
}

SETTINGS_ROUTES: dict[str, Any] = {
    AUTH_STATUS: ok(AUTH),
    PREPARED: ok([PREPARED_ENTRY]),
    REPORTS: ok([{"name": "r1"}, {"name": "r2"}, {"name": "r3"}]),
    TRAINING: ok([{"id": "run-1"}, {"id": "run-2"}]),
}
DATASETS_ROUTES: dict[str, Any] = {
    DATASETS: ok(CATALOG),
    AUTH_STATUS: ok(AUTH),
    PREPARED: ok([PREPARED_ENTRY]),
}
# A 401 triggers the real silent-refresh path; with no valid refresh token the session is cleared.
REFRESH_REJECTED = {REFRESH: failure(401, "Invalid refresh token")}


def _settings(**overrides: Any) -> dict[str, Any]:
    return {"view": "settings", "routes": {**SETTINGS_ROUTES, **overrides}}


def _datasets(**overrides: Any) -> dict[str, Any]:
    return {"view": "datasets", "routes": {**DATASETS_ROUTES, **overrides}}


def _stat(html: str, label: str) -> tuple[str, str]:
    """(value, footer) of one stat card."""
    match = re.search(
        r'<span class="stat-label">(?:<span[^>]*></span>)?'
        + re.escape(label)
        + r'</span><span class="stat-value">([^<]*)</span>'
        + r'(?:<span class="stat-foot">([^<]*)</span>)?',
        html,
    )
    assert match, f"stat card {label!r} not rendered"
    return match.group(1), match.group(2) or ""


def _errors(html: str) -> list[str]:
    """Kinds of every error panel on the page."""
    return re.findall(r'data-error-kind="([^"]+)"', html)


def _retry_keys(html: str) -> list[str]:
    return re.findall(r'data-retry="([^"]+)"', html)


# --------------------------------------------------------------------------- Settings


def test_settings_populated_shows_real_values_and_no_errors() -> None:
    html = run_view("settings", _settings())["frames"][0]["html"]

    assert _errors(html) == []
    assert _stat(html, "Prepared Artifacts") == ("1", "on disk")
    assert _stat(html, "Prepared Samples") == ("150", "across pools")
    assert _stat(html, "Training Runs") == ("2", "persisted")
    assert _stat(html, "Report Files") == ("3", "artifact entries")
    assert "huggingface" in html and "prep-001" in html


def test_settings_loading_state_is_shown_while_requests_are_pending() -> None:
    frame = run_view("settings", _settings(**{AUTH_STATUS: {"hang": True}}))["frames"][0]

    assert frame["status"] == "pending"
    assert "Loading settings" in frame["loading"]
    assert "Prepared Artifacts" not in frame["loading"]  # nothing is invented while loading


def test_settings_genuinely_empty_is_reported_as_empty_not_as_a_failure() -> None:
    html = run_view("settings", _settings(**{PREPARED: ok([]), REPORTS: ok([]), TRAINING: ok([])}))[
        "frames"
    ][0]["html"]

    assert _errors(html) == []
    assert "Nothing is prepared on disk yet." in html
    assert _stat(html, "Prepared Artifacts") == ("0", "on disk")  # a real, successful zero
    assert _stat(html, "Training Runs") == ("0", "persisted")


def test_settings_success_with_no_auth_status_is_empty_not_unavailable() -> None:
    html = run_view("settings", _settings(**{AUTH_STATUS: ok(None)}))["frames"][0]["html"]

    assert _errors(html) == []
    assert "The server returned no dataset authentication status." in html


def test_settings_401_is_an_auth_failure_with_sign_in_and_no_retry() -> None:
    routes = {key: failure(401, "Not authenticated") for key in SETTINGS_ROUTES}
    outcome = run_view("settings", {"view": "settings", "routes": {**routes, **REFRESH_REJECTED}})
    html = outcome["frames"][0]["html"]

    assert set(_errors(html)) == {"unauthenticated"}
    assert "Session expired (HTTP 401)" in html
    assert 'href="#/login"' in html
    assert _retry_keys(html) == []  # retrying cannot fix an expired session
    assert "Nothing is prepared on disk yet." not in html
    assert _stat(html, "Prepared Artifacts") == ("—", "unavailable")
    assert "qg.access" not in outcome["storage"]  # the dead session was cleared by auth.js


def test_settings_403_is_a_permission_failure_not_an_empty_dataset() -> None:
    html = run_view("settings", _settings(**{PREPARED: failure(403, "Forbidden")}))["frames"][0][
        "html"
    ]

    assert _errors(html) == ["forbidden"]
    assert "Permission denied (HTTP 403)" in html
    assert _retry_keys(html) == []
    assert "Nothing is prepared on disk yet." not in html
    assert _stat(html, "Prepared Artifacts") == ("—", "unavailable")
    assert _stat(html, "Prepared Samples") == ("—", "unavailable")
    assert "huggingface" in html  # the independent auth request still succeeded


def test_settings_500_is_a_server_error_with_retry_and_no_zero_metrics() -> None:
    html = run_view(
        "settings",
        _settings(**{TRAINING: failure(500, "Internal error"), PREPARED: failure(500, "x")}),
    )["frames"][0]["html"]

    assert _errors(html).count("server") == 2
    assert "Server error (HTTP 500)" in html
    assert sorted(_retry_keys(html)) == ["prepared", "runs"]
    assert _stat(html, "Training Runs") == ("—", "unavailable")
    assert _stat(html, "Prepared Artifacts") == ("—", "unavailable")
    assert _stat(html, "Report Files") == ("3", "artifact entries")  # healthy source unaffected


def test_settings_network_failure_names_the_unreachable_api() -> None:
    routes: dict[str, Any] = {key: {"network": True} for key in SETTINGS_ROUTES}
    html = run_view("settings", {"view": "settings", "routes": routes})["frames"][0]["html"]

    assert set(_errors(html)) == {"network"}
    assert "API unreachable" in html and "Cannot reach the Q-Guardian API" in html
    assert sorted(_retry_keys(html)) == ["auth", "prepared", "reports", "runs"]
    assert "Nothing is prepared on disk yet." not in html


def test_settings_partial_failure_keeps_the_healthy_sections_visible() -> None:
    html = run_view("settings", _settings(**{REPORTS: failure(500, "report store down")}))[
        "frames"
    ][0]["html"]

    assert _errors(html) == ["server"]
    assert "Report files: Server error (HTTP 500)" in html
    assert _stat(html, "Report Files") == ("—", "unavailable")
    assert _stat(html, "Prepared Artifacts") == ("1", "on disk")
    assert _stat(html, "Training Runs") == ("2", "persisted")
    assert "huggingface" in html and "prep-001" in html


def test_settings_unexpected_response_shape_is_a_failure_not_empty() -> None:
    html = run_view("settings", _settings(**{PREPARED: ok({"not": "a list"})}))["frames"][0]["html"]

    assert "The server returned an unexpected response." in html
    assert "Nothing is prepared on disk yet." not in html
    assert _stat(html, "Prepared Artifacts") == ("—", "unavailable")


def test_settings_retry_reloads_only_the_failed_section_and_recovers() -> None:
    outcome = run_view(
        "settings",
        {
            "view": "settings",
            "routes": {**SETTINGS_ROUTES, PREPARED: [failure(500, "boom"), ok([PREPARED_ENTRY])]},
            "steps": [{"click": {"attr": "data-retry", "value": "prepared"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _retry_keys(before) == ["prepared"]
    assert _errors(after) == []
    assert _stat(after, "Prepared Artifacts") == ("1", "on disk")
    assert "prep-001" in after
    # Only the failed endpoint was requested again.
    assert outcome["calls"].count(f"GET {PREPARED}") == 2
    assert outcome["calls"].count(f"GET {AUTH_STATUS}") == 1
    assert outcome["calls"].count(f"GET {REPORTS}") == 1
    assert outcome["calls"].count(f"GET {TRAINING}") == 1


def test_settings_retry_that_fails_again_stays_an_error() -> None:
    outcome = run_view(
        "settings",
        {
            "view": "settings",
            "routes": {**SETTINGS_ROUTES, PREPARED: failure(503, "maintenance")},
            "steps": [{"click": {"attr": "data-retry", "value": "prepared"}}],
        },
    )
    after = outcome["frames"][-1]["html"]

    assert _errors(after) == ["unavailable"]
    assert "Service unavailable (HTTP 503)" in after
    assert _stat(after, "Prepared Artifacts") == ("—", "unavailable")


def test_settings_refresh_reloads_everything() -> None:
    outcome = run_view(
        "settings",
        {
            "view": "settings",
            "routes": {**SETTINGS_ROUTES, AUTH_STATUS: [failure(500, "boom"), ok(AUTH)]},
            "steps": [{"click": {"id": "refreshSettings"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _errors(before) == ["server"]
    assert _errors(after) == []
    assert all(outcome["calls"].count(f"GET {p}") == 2 for p in SETTINGS_ROUTES)


def test_error_text_never_exposes_tokens_or_stack_traces() -> None:
    leaky = (
        "db error Authorization: Bearer abc.def.ghi password=hunter2 "
        "api_key=sk-live-123 eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl\n"
        'Traceback (most recent call last):\n  File "/srv/app.py", line 9, in handler'
    )
    outcome = run_view("settings", _settings(**{PREPARED: failure(500, leaky)}))
    html = outcome["frames"][0]["html"]

    assert "[redacted" in html
    for secret in (
        "abc.def.ghi",
        "hunter2",
        "sk-live-123",
        "eyJhbGciOi",
        "Traceback",
        "/srv/app.py",
    ):
        assert secret not in html
    for stored in SIGNED_IN.values():  # the session's own tokens are never rendered either
        assert stored not in html


def test_error_text_is_html_escaped_and_bounded() -> None:
    message = "<img src=x onerror=alert(1)>" + "A" * 1000
    html = run_view("settings", _settings(**{PREPARED: failure(500, message)}))["frames"][0]["html"]

    assert "<img src=x" not in html
    assert "&lt;img src=x" in html
    assert "A" * 300 not in html


# --------------------------------------------------------------------------- Datasets


def test_datasets_populated_shows_catalog_counts_and_prepare_buttons() -> None:
    html = run_view("datasets", _datasets())["frames"][0]["html"]

    assert _errors(html) == []
    assert _stat(html, "Catalog") == ("2", "registered datasets")
    assert _stat(html, "Public") == ("1", "no token required")
    assert _stat(html, "Gated") == ("1", "token required")
    assert _stat(html, "Prepared") == ("1", "150 samples staged")
    assert re.findall(r'data-prepare="([^"]+)"', html) == ["cicids2017", "gated-set"]


def test_datasets_loading_state_is_shown_while_requests_are_pending() -> None:
    frame = run_view("datasets", _datasets(**{DATASETS: {"hang": True}}))["frames"][0]

    assert frame["status"] == "pending"
    assert "Loading datasets" in frame["loading"]


def test_datasets_empty_catalog_is_empty_not_a_failure() -> None:
    html = run_view("datasets", _datasets(**{DATASETS: ok([]), PREPARED: ok([])}))["frames"][0][
        "html"
    ]

    assert _errors(html) == []
    assert "The catalog is empty: no datasets are registered." in html
    assert "No datasets are prepared yet." in html
    assert _stat(html, "Catalog") == ("0", "registered datasets")


def test_datasets_401_is_an_auth_failure_not_an_empty_catalog() -> None:
    routes = {key: failure(401, "Not authenticated") for key in DATASETS_ROUTES}
    html = run_view("datasets", {"view": "datasets", "routes": {**routes, **REFRESH_REJECTED}})[
        "frames"
    ][0]["html"]

    assert set(_errors(html)) == {"unauthenticated"}
    assert 'href="#/login"' in html
    assert _retry_keys(html) == []
    assert "The catalog is empty" not in html
    assert _stat(html, "Catalog") == ("—", "unavailable")
    assert "data-prepare" not in html  # no actions offered on a catalog that never loaded


def test_datasets_403_on_catalog_is_a_permission_failure() -> None:
    html = run_view("datasets", _datasets(**{DATASETS: failure(403, "Forbidden")}))["frames"][0][
        "html"
    ]

    assert _errors(html) == ["forbidden"]
    assert "Permission denied (HTTP 403)" in html
    assert "The catalog is empty" not in html
    assert _stat(html, "Catalog") == ("—", "unavailable")
    assert _stat(html, "Prepared") == ("1", "150 samples staged")  # independent data survives


def test_datasets_500_is_a_server_error_with_retry() -> None:
    html = run_view("datasets", _datasets(**{DATASETS: failure(500, "catalog backend down")}))[
        "frames"
    ][0]["html"]

    assert _errors(html) == ["server"]
    assert "Server error (HTTP 500)" in html and "catalog backend down" in html
    assert _retry_keys(html) == ["catalog"]


def test_datasets_network_failure_names_the_unreachable_api() -> None:
    routes: dict[str, Any] = {key: {"network": True} for key in DATASETS_ROUTES}
    html = run_view("datasets", {"view": "datasets", "routes": routes})["frames"][0]["html"]

    assert set(_errors(html)) == {"network"}
    assert "Cannot reach the Q-Guardian API" in html
    assert sorted(_retry_keys(html)) == ["auth", "catalog", "prepared"]
    assert "No datasets are prepared yet." not in html


def test_datasets_partial_failure_keeps_catalog_and_prepare_actions() -> None:
    html = run_view("datasets", _datasets(**{PREPARED: failure(500, "manifest store down")}))[
        "frames"
    ][0]["html"]

    assert _errors(html) == ["server"]
    assert _stat(html, "Catalog") == ("2", "registered datasets")
    assert _stat(html, "Prepared") == ("—", "unavailable")
    assert "No datasets are prepared yet." not in html
    assert re.findall(r'data-prepare="([^"]+)"', html) == ["cicids2017", "gated-set"]
    assert _retry_keys(html) == ["prepared"]


def test_datasets_retry_reloads_only_the_failed_section_and_recovers() -> None:
    outcome = run_view(
        "datasets",
        {
            "view": "datasets",
            "routes": {**DATASETS_ROUTES, DATASETS: [failure(500, "boom"), ok(CATALOG)]},
            "steps": [{"click": {"attr": "data-retry", "value": "catalog"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _retry_keys(before) == ["catalog"]
    assert _errors(after) == []
    assert _stat(after, "Catalog") == ("2", "registered datasets")
    assert outcome["calls"].count(f"GET {DATASETS}") == 2
    assert outcome["calls"].count(f"GET {AUTH_STATUS}") == 1
    assert outcome["calls"].count(f"GET {PREPARED}") == 1


def test_datasets_prepare_success_keeps_the_queued_job_visible() -> None:
    """The job card used to be wiped by an immediate full re-render."""
    outcome = run_view(
        "datasets",
        {
            "view": "datasets",
            "routes": {
                **DATASETS_ROUTES,
                f"POST {DATASETS}/cicids2017/prepare": ok(JOB),
                PREPARED: [ok([]), ok([PREPARED_ENTRY])],
            },
            "steps": [{"click": {"attr": "data-prepare", "value": "cicids2017"}}],
        },
    )
    after = outcome["frames"][-1]["html"]

    assert "Preparation Queued" in after and "job-42" in after
    assert _stat(after, "Prepared") == ("1", "150 samples staged")  # inventory was refreshed
    assert outcome["toasts"] == ["Preparation queued for cicids2017."]
    assert outcome["calls"].count(f"GET {DATASETS}") == 1  # the catalog was not reloaded


@pytest.mark.parametrize(
    ("status", "kind", "heading"),
    [
        (403, "forbidden", "Permission denied (HTTP 403)"),
        (500, "server", "Server error (HTTP 500)"),
    ],
)
def test_datasets_prepare_failure_is_reported_without_a_retry_loop(
    status: int, kind: str, heading: str
) -> None:
    outcome = run_view(
        "datasets",
        {
            "view": "datasets",
            "routes": {
                **DATASETS_ROUTES,
                f"POST {DATASETS}/cicids2017/prepare": failure(status, "cannot queue"),
            },
            "steps": [{"click": {"attr": "data-prepare", "value": "cicids2017"}}],
        },
    )
    after = outcome["frames"][-1]["html"]

    assert kind in _errors(after)
    assert f"Could not queue preparation: {heading}" in after
    assert _retry_keys(after) == []  # pressing Prepare again is the retry
    assert "Preparation Queued" not in after
    assert outcome["toasts"] == []
