"""Detection view: a failed request is a classified error with Retry, never an empty list.

The history list and a single report are both run for real under node (see ``ui_harness``). Before
this change both showed the raw exception message with no way to retry, unlike the other console
views.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from .ui_harness import failure, ok, requires_node, run_view

pytestmark = requires_node

LIST = "/api/v1/analysis"
REPORT = "/api/v1/analysis/abc-123"
REFRESH_DENIED = {"POST /api/v1/auth/refresh": failure(401, "Invalid refresh token")}

ITEM = {
    "analysis_id": "deadbeef-0000-4000-8000-000000000001",
    "timestamp": "2026-12-05T10:00:00+00:00",
    "decision": "block",
    "risk_score": 0.9,
    "finding_count": 1,
    "high_severity_count": 1,
    "processing_time_ms": 12,
    "inference": None,
    "payload": {},
}


def _errors(html: str) -> list[str]:
    return re.findall(r'data-error-kind="([^"]+)"', html)


def _list(response: Any, **extra: Any) -> dict[str, Any]:
    routes = {LIST: response, **REFRESH_DENIED}
    return run_view(
        "detection",
        {"view": "detection", "routes": routes, **extra},
        extra_views=("inference_panels",),
    )


def _report(response: Any, **extra: Any) -> dict[str, Any]:
    routes = {REPORT: response, **REFRESH_DENIED}
    return run_view(
        "detection",
        {"view": "detection", "params": {"id": "abc-123"}, "routes": routes, **extra},
        extra_views=("inference_panels",),
    )


CASES = [
    (failure(401, "Not authenticated"), "unauthenticated", "Session expired (HTTP 401)", False),
    (failure(403, "Forbidden"), "forbidden", "Permission denied (HTTP 403)", False),
    (
        failure(503, "Unable to verify token revocation status"),
        "unavailable",
        "Service unavailable (HTTP 503)",
        True,
    ),
    (failure(500, "boom"), "server", "Server error (HTTP 500)", True),
    ({"network": True}, "network", "API unreachable", True),
]


@pytest.mark.parametrize(("response", "kind", "heading", "retry"), CASES)
def test_history_failure_is_classified_and_retryable_only_when_it_can_be(
    response: dict[str, Any], kind: str, heading: str, retry: bool
) -> None:
    html = _list(response)["frames"][0]["html"]

    assert _errors(html) == [kind]
    assert f"Could not load scan history: {heading}" in html
    assert ('data-retry="detection"' in html) is retry
    assert "<table" not in html  # a failure is never shown as an empty list
    assert "No scans" not in html


@pytest.mark.parametrize(("response", "kind", "heading", "retry"), CASES)
def test_report_failure_is_classified_and_keeps_a_way_back(
    response: dict[str, Any], kind: str, heading: str, retry: bool
) -> None:
    html = _report(response)["frames"][0]["html"]

    assert _errors(html) == [kind]
    assert f"Could not load the detection report: {heading}" in html
    assert ('data-retry="detection-report"' in html) is retry
    assert 'href="#/detection"' in html  # Back to Detection survives the failure


def test_the_raw_server_message_is_not_the_only_thing_shown() -> None:
    html = _list(failure(503, "Unable to verify token revocation status"))["frames"][0]["html"]

    assert "Service unavailable (HTTP 503)" in html
    assert html.count("Unable to verify token revocation status") <= 1  # detail, not the headline


def test_retry_on_the_history_list_recovers() -> None:
    outcome = run_view(
        "detection",
        extra_views=("inference_panels",),
        scenario={
            "view": "detection",
            "routes": {LIST: [failure(503, "down"), ok([ITEM])]},
            "steps": [{"click": {"attr": "data-retry", "value": "detection"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _errors(before) == ["unavailable"]
    assert _errors(after) == []
    assert "deadbeef" in after
    assert outcome["calls"].count(f"GET {LIST}?limit=20") == 2


def test_retry_on_a_report_recovers() -> None:
    record = {**ITEM, "analysis_id": "abc-123", "payload": {"original_prompt": "hello"}}
    outcome = run_view(
        "detection",
        extra_views=("inference_panels",),
        scenario={
            "view": "detection",
            "params": {"id": "abc-123"},
            "routes": {REPORT: [failure(503, "down"), ok(record)]},
            "steps": [{"click": {"attr": "data-retry", "value": "detection-report"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert _errors(before) == ["unavailable"]
    assert _errors(after) == []
    assert "Detection Report" in after and "hello" in after
    assert outcome["calls"].count(f"GET {REPORT}") == 2
