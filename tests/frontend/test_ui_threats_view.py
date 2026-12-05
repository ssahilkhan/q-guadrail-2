"""Threat Monitoring renders what the analysis history really contains, and says so honestly.

The view reads ``GET /api/v1/analysis`` (the same persisted history Detection uses; there is no
second data source). These tests run the real view under node against a scripted server.
Regressions covered: a clean analysis was labelled severity "low", a finding without a severity was
counted as "low", an empty history read "No threats matched the current filters", a truncated
history looked complete, and a failed load was not distinguished by cause.
"""

from __future__ import annotations

import re
from typing import Any

from .ui_harness import failure, ok, requires_node, run_view

pytestmark = requires_node

ANALYSIS = "/api/v1/analysis"
LIST_PATH = f"{ANALYSIS}"


def _item(
    analysis_id: str,
    *,
    decision: str = "ALLOW",
    risk: float = 0.1,
    severities: tuple[str | None, ...] = (),
    timestamp: str = "2026-01-02T03:04:05Z",
) -> dict[str, Any]:
    findings = [
        {"category": "prompt_injection", **({"severity": s} if s is not None else {})}
        for s in severities
    ]
    return {
        "analysis_id": analysis_id,
        "decision": decision,
        "risk_score": risk,
        "is_valid": True,
        "finding_count": len(findings),
        "high_severity_count": sum(1 for s in severities if s in {"high", "critical"}),
        "processing_time_ms": 12.5,
        "timestamp": timestamp,
        "ml_status": "available",
        "detection_degraded": False,
        "detection": {},
        "payload": {"analysis_id": analysis_id, "findings": findings},
    }


def _scenario(items: list[dict[str, Any]] | None = None, **extra: Any) -> dict[str, Any]:
    response = (
        ok(items if items is not None else []) if "response" not in extra else extra.pop("response")
    )
    return {"view": "threats", "routes": {LIST_PATH: response}, **extra}


def _rows(html: str) -> dict[str, str]:
    """analysis id -> the cells of its table row (plain text)."""
    rows: dict[str, str] = {}
    for row in re.findall(r"<tr>(.*?)</tr>", html, flags=re.S):
        match = re.search(r'<a class="row-link" href="#/detection/([^"]+)"', row)
        if match:
            rows[match.group(1)] = re.sub(r"<[^>]+>", " ", row)
    return rows


def _badges(row: str) -> list[str]:
    return re.sub(r"\s+", " ", row).split()


def test_populated_history_lists_real_analyses_with_links_to_detection() -> None:
    items = [
        _item("scan-clean", decision="ALLOW", risk=0.05),
        _item("scan-bad", decision="BLOCK", risk=0.92, severities=("low", "critical", "high")),
    ]
    html = run_view("threats", _scenario(items))["frames"][0]["html"]

    rows = _rows(html)
    assert set(rows) == {"scan-clean", "scan-bad"}
    assert "3 finding(s) (1 critical / 1 high)" in rows["scan-bad"]
    assert "Critical" in rows["scan-bad"] and "Block" in rows["scan-bad"]
    assert "Showing 2 of 2 loaded" in html
    assert "error-state" not in html


def test_clean_analysis_has_no_severity_rather_than_an_invented_low() -> None:
    html = run_view("threats", _scenario([_item("scan-clean")]))["frames"][0]["html"]

    row = _rows(html)["scan-clean"]
    assert "0 finding(s)" in row
    assert "none" in row
    assert "Low" not in row


def test_finding_without_a_severity_is_unknown_not_low() -> None:
    html = run_view("threats", _scenario([_item("scan-x", severities=(None,))]))["frames"][0][
        "html"
    ]

    row = _rows(html)["scan-x"]
    assert "unknown" in row
    assert "Low" not in row


def test_max_severity_is_the_highest_real_severity() -> None:
    html = run_view("threats", _scenario([_item("scan-m", severities=("low", "medium", None))]))[
        "frames"
    ][0]["html"]

    assert "Medium" in _rows(html)["scan-m"]


def test_empty_history_says_nothing_was_persisted_not_that_filters_matched_nothing() -> None:
    html = run_view("threats", _scenario([]))["frames"][0]["html"]

    assert "No analyses have been persisted yet." in html
    assert "matched the current filters" not in html
    assert "error-state" not in html
    assert "Showing 0 of 0 loaded" in html


def test_filters_that_match_nothing_are_reported_as_a_filter_miss() -> None:
    outcome = run_view(
        "threats",
        _scenario(
            [_item("scan-low", severities=("low",))],
            steps=[{"click": {"attr": "data-severity", "value": "critical"}}],
        ),
    )
    html = outcome["frames"][-1]["html"]

    assert "No threats matched the current filters." in html
    assert "No analyses have been persisted yet." not in html
    assert "Showing 0 of 1 loaded" in html


def test_no_findings_filter_selects_only_clean_analyses() -> None:
    outcome = run_view(
        "threats",
        _scenario(
            [_item("scan-clean"), _item("scan-bad", severities=("high",))],
            steps=[{"click": {"attr": "data-severity", "value": "none"}}],
        ),
    )

    assert set(_rows(outcome["frames"][-1]["html"])) == {"scan-clean"}


def test_search_filters_the_loaded_history() -> None:
    outcome = run_view(
        "threats",
        _scenario(
            [_item("alpha-1"), _item("beta-2")],
            steps=[{"input": {"id": "threatSearch", "set": "beta"}}],
        ),
    )

    assert set(_rows(outcome["frames"][-1]["html"])) == {"beta-2"}


def test_a_full_page_discloses_that_older_analyses_may_exist() -> None:
    items = [_item(f"scan-{n:03d}") for n in range(200)]
    outcome = run_view("threats", _scenario(items))
    html = outcome["frames"][0]["html"]

    assert "Showing 200 of 200 loaded" in html
    assert "returns at most 200 analyses; older ones are not shown" in html
    assert outcome["calls"] == [f"GET {ANALYSIS}?limit=200"]


def test_a_partial_page_does_not_claim_truncation() -> None:
    html = run_view("threats", _scenario([_item(f"scan-{n}") for n in range(5)]))["frames"][0][
        "html"
    ]

    assert "older ones are not shown" not in html


def test_loading_state_is_shown_while_the_request_is_pending() -> None:
    frame = run_view("threats", _scenario(response={"hang": True}))["frames"][0]

    assert frame["status"] == "pending"
    assert "Loading threats" in frame["loading"]


def test_server_error_is_reported_with_status_and_offers_retry() -> None:
    html = run_view("threats", _scenario(response=failure(500, "history store down")))["frames"][0][
        "html"
    ]

    assert "Could not load threats: Server error (HTTP 500)" in html
    assert "history store down" in html
    assert 'id="retryThreats"' in html
    assert "No analyses have been persisted yet." not in html


def test_network_failure_is_reported_as_unreachable() -> None:
    html = run_view("threats", _scenario(response={"network": True}))["frames"][0]["html"]

    assert "API unreachable" in html and "Cannot reach the Q-Guardian API" in html
    assert 'id="retryThreats"' in html


def test_403_is_a_permission_failure_without_a_pointless_retry() -> None:
    html = run_view("threats", _scenario(response=failure(403, "Forbidden")))["frames"][0]["html"]

    assert "Permission denied (HTTP 403)" in html
    assert 'id="retryThreats"' not in html
    assert "No analyses have been persisted yet." not in html


def test_401_is_a_session_failure_with_sign_in() -> None:
    outcome = run_view(
        "threats",
        {
            "view": "threats",
            "routes": {
                LIST_PATH: failure(401, "Not authenticated"),
                "POST /api/v1/auth/refresh": failure(401, "Invalid refresh token"),
            },
        },
    )
    html = outcome["frames"][0]["html"]

    assert "Session expired (HTTP 401)" in html
    assert 'href="#/login"' in html
    assert 'id="retryThreats"' not in html


def test_a_success_that_is_not_a_list_is_a_failure_not_an_empty_history() -> None:
    html = run_view("threats", _scenario(response=ok({"unexpected": "shape"})))["frames"][0]["html"]

    assert "The server returned an unexpected response." in html
    assert "No analyses have been persisted yet." not in html


def test_retry_after_a_failure_loads_the_history() -> None:
    outcome = run_view(
        "threats",
        _scenario(
            response=[failure(500, "boom"), ok([_item("scan-1")])],
            steps=[{"click": {"id": "retryThreats"}}],
        ),
    )
    before, after = (frame["html"] for frame in outcome["frames"])

    assert "Server error (HTTP 500)" in before
    assert set(_rows(after)) == {"scan-1"}
    assert "error-state" not in after
    assert len(outcome["calls"]) == 2
