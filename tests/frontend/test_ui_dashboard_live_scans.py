"""Dashboard: live-scan counts and decision distribution come from ``/console/summary``.

Regression for a bug where the Live Scan Decisions card was fed the ``/analytics/summary`` payload
(batch-evaluation data, no ``history`` object), so it always rendered "No security scans recorded
yet" no matter how many scans were stored. The ``history`` object that carries ``blocked`` /
``review`` / ``warn`` / ``allowed`` / ``total_stored`` / ``displayed`` is on ``/console/summary``.

Run for real under node (see ``ui_harness``) against mocked payloads shaped like the two endpoints.
No database is involved: the 485-scan scenario is pure test data.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from .ui_harness import ok, requires_node, run_view

pytestmark = requires_node

ANALYTICS = "/api/v1/analytics/summary"
SCANS = "/api/v1/scans"
HEALTH = "/api/v1/health"
STATUS = "/api/v1/system/status"
CONSOLE = "/api/v1/console/summary"

# 485 stored live scans; the repository only returns the newest 200 of them.
TOTAL_STORED = 485
DISPLAYED = 200
DISTRIBUTION = {"blocked": 120, "review": 210, "warn": 45, "allowed": 110}
assert sum(DISTRIBUTION.values()) == TOTAL_STORED


def _analytics(**overrides: Any) -> dict[str, Any]:
    """Batch-evaluation aggregates. Deliberately has no ``history`` key, like the real endpoint."""
    body: dict[str, Any] = {
        "datasets": {"catalog": 4, "prepared": 2},
        "training": {"runs": 3, "trained_models": 2},
        "data": {"prepared_samples": 1000, "prepared_malicious": 400, "prepared_benign": 600},
        "scans": {
            "total": 7,
            "scans_with_metrics": 5,
            "avg_detection_rate": 0.91,
            "by_verdict": {},
        },
        "timeline": [],
        "generated_at": "2026-12-06T10:00:00+00:00",
    }
    return {**body, **overrides}


def _backends(*, hardware: bool = False) -> list[dict[str, Any]]:
    return [
        {
            "id": "local-simulator",
            "label": "Local simulator",
            "available": True,
            "is_hardware": False,
        },
        {
            "id": "qiskit-aer",
            "label": "Qiskit Aer simulator",
            "available": False,
            "is_hardware": False,
        },
        {
            "id": "pennylane",
            "label": "PennyLane simulator",
            "available": True,
            "is_hardware": hardware,
        },
    ]


def _console(history: Any = "default", **overrides: Any) -> dict[str, Any]:
    if history == "default":
        history = {"displayed": DISPLAYED, "total_stored": TOTAL_STORED, **DISTRIBUTION}
    body: dict[str, Any] = {
        "inference": {
            "scope": "live_prompt_scans",
            "scans": DISPLAYED,
            "unrecorded": 3,
            "executed_mode": {"ml": 150, "hybrid": 50},
            "requested_mode": {"auto": 120, "hybrid": 80},
            "mode_not_fulfilled": 7,
            "ml_status": {"available": 197, "model_not_found": 3},
            "quantum_contributed": 12,
            "quantum_backend_used": {"local-simulator": 12},
            "quantum_backend_refused": 0,
        },
        "quantum": {"scan_backends": _backends(), "capability": {"local_simulator": True}},
        "history": history,
    }
    if history is None:
        del body["history"]
    return {**body, **overrides}


def _render(console: dict[str, Any] | None, analytics: dict[str, Any] | None = None) -> str:
    routes: dict[str, Any] = {
        ANALYTICS: ok(analytics if analytics is not None else _analytics()),
        SCANS: ok([]),
        HEALTH: {"status": 200, "body": {"status": "healthy", "database": {"status": "healthy"}}},
        STATUS: ok({"status": "operational"}),
        CONSOLE: ok(console) if console is not None else {"status": 500, "body": {}},
    }
    outcome = run_view("dashboard", {"routes": routes})
    html: str = outcome["frames"][-1]["html"]
    return html


def _card(html: str, title: str, until: str) -> str:
    start = html.index(f'<div class="card-title">{title}</div>')
    return html[start : html.index(until, start)]


def _distribution(html: str) -> dict[str, int]:
    card = _card(html, "Live Scan Decisions", "Prepared Data</div>")
    return {
        label: int(value)
        for label, value in re.findall(
            r'dist-label">([^<]+)</span>.*?dist-value">(\d+)</span>', card, flags=re.S
        )
    }


def _stat(html: str, label: str) -> tuple[str, str]:
    match = re.search(
        rf'stat-label">(?:<span[^>]*></span>)?{re.escape(label)}</span>'
        r'<span class="stat-value">([^<]*)</span>(?:<span class="stat-foot">([^<]*)</span>)?',
        html,
    )
    assert match, f"stat card {label!r} not rendered"
    return match.group(1), match.group(2) or ""


def _kv(html: str, key: str) -> str:
    match = re.search(
        rf'kv-key">{re.escape(key)}</div><div class="kv-value[^"]*">(.*?)</div>', html
    )
    assert match, f"key/value {key!r} not rendered"
    return match.group(1)


# ---- 485 stored, 200 displayed -----------------------------------------------------------------


def test_485_stored_scans_render_the_full_distribution() -> None:
    html = _render(_console())

    dist = _distribution(html)
    assert dist == {"Allowed": 110, "Warn": 45, "Review": 210, "Blocked": 120}
    assert sum(dist.values()) == TOTAL_STORED
    assert "No security scans recorded yet" not in html


def test_live_scans_stat_is_the_stored_total_not_the_200_window() -> None:
    html = _render(_console())

    value, foot = _stat(html, "Live scans")
    assert value == str(TOTAL_STORED)
    assert str(DISPLAYED) in foot  # the newest-200 window is still disclosed
    assert "newest 200 of 485" in html


def test_newest_200_window_is_disclosed_next_to_the_distribution() -> None:
    html = _render(_console())

    card = _card(html, "Live Scan Decisions", "Prepared Data</div>")
    assert "485 stored live scans" in card
    assert "newest 200" in card


def test_all_scans_displayed_says_so() -> None:
    history = {
        "displayed": 12,
        "total_stored": 12,
        "blocked": 3,
        "review": 3,
        "warn": 3,
        "allowed": 3,
    }
    html = _render(_console(history, inference={**_console()["inference"], "scans": 12}))

    assert "All 12 stored live scans" in _card(html, "Live Scan Decisions", "Prepared Data</div>")
    value, foot = _stat(html, "Live scans")
    assert (value, foot) == ("12", "stored")


def test_decisions_outside_the_four_verdicts_are_shown_not_hidden() -> None:
    history = {
        "displayed": 200,
        "total_stored": 100,
        "blocked": 10,
        "review": 20,
        "warn": 30,
        "allowed": 30,
    }
    dist = _distribution(_render(_console(history)))

    assert dist["Other / unrecorded"] == 10
    assert sum(dist.values()) == 100


# ---- Empty database, missing and malformed history ---------------------------------------------


def test_empty_state_only_when_the_stored_count_is_zero() -> None:
    empty = {"displayed": 0, "total_stored": 0, "blocked": 0, "review": 0, "warn": 0, "allowed": 0}
    html = _render(_console(empty, inference={**_console()["inference"], "scans": 0}))

    card = _card(html, "Live Scan Decisions", "Prepared Data</div>")
    assert "No security scans recorded yet" in card
    assert "dist-row" not in card
    assert _stat(html, "Live scans")[0] == "0"


def test_one_stored_scan_is_not_an_empty_state() -> None:
    history = {
        "displayed": 1,
        "total_stored": 1,
        "blocked": 0,
        "review": 0,
        "warn": 0,
        "allowed": 1,
    }
    card = _card(_render(_console(history)), "Live Scan Decisions", "Prepared Data</div>")

    assert "No security scans recorded yet" not in card
    assert "dist-row" in card


@pytest.mark.parametrize(
    "history",
    [
        None,  # key absent
        "garbage",
        [],
        {"displayed": "200", "total_stored": "485", "blocked": 1},  # numbers as strings
        {"displayed": 200, "total_stored": -5, "blocked": 0, "review": 0, "warn": 0, "allowed": 0},
        {
            "displayed": 200,
            "total_stored": 485,
            "blocked": "many",
            "review": 0,
            "warn": 0,
            "allowed": 0,
        },
        {"displayed": 200, "total_stored": 4.5, "blocked": 0, "review": 0, "warn": 0, "allowed": 0},
        {"blocked": 1, "review": 2, "warn": 3, "allowed": 4},  # no total, no displayed
    ],
)
def test_missing_or_malformed_history_is_unavailable_not_empty(history: Any) -> None:
    html = _render(_console(history))

    card = _card(html, "Live Scan Decisions", "Prepared Data</div>")
    assert "unavailable" in card
    # must not claim there are no scans, and must not invent a distribution
    assert "No security scans recorded yet" not in card
    assert "dist-row" not in card
    # the rest of the dashboard still renders
    assert "Service Health" in html and "Recent Batch Evaluation Scans" in html


def test_missing_total_falls_back_to_displayed() -> None:
    history = {"displayed": 6, "blocked": 1, "review": 1, "warn": 1, "allowed": 3}
    dist = _distribution(_render(_console(history)))

    assert dist == {"Allowed": 3, "Warn": 1, "Review": 1, "Blocked": 1}
    assert sum(dist.values()) == 6


def test_console_summary_failure_leaves_the_rest_of_the_dashboard() -> None:
    html = _render(None)

    assert "Live scan statistics are unavailable." in html
    assert "unavailable" in _card(html, "Live Scan Decisions", "Prepared Data</div>")
    assert "Service Health" in html and "Batch Evaluation Scans" in html


# ---- API response loading ----------------------------------------------------------------------


def test_history_is_read_from_console_summary_not_analytics_summary() -> None:
    """Bogus counts on the analytics payload must be ignored; the console payload wins."""
    decoy = {"displayed": 1, "total_stored": 1, "blocked": 1, "review": 0, "warn": 0, "allowed": 0}
    html = _render(_console(), analytics=_analytics(history=decoy))

    assert _distribution(html) == {"Allowed": 110, "Warn": 45, "Review": 210, "Blocked": 120}


def test_analytics_summary_alone_cannot_populate_the_distribution() -> None:
    """The original bug: analytics data present, console history absent -> not 'no scans'."""
    html = _render(_console(None))

    card = _card(html, "Live Scan Decisions", "Prepared Data</div>")
    assert "No security scans recorded yet" not in card


def test_dashboard_requests_both_summaries() -> None:
    outcome = run_view(
        "dashboard",
        {
            "routes": {
                ANALYTICS: ok(_analytics()),
                SCANS: ok([]),
                HEALTH: {"status": 200, "body": {"status": "healthy"}},
                STATUS: ok({"status": "operational"}),
                CONSOLE: ok(_console()),
            }
        },
    )

    gets = [call for call in outcome["calls"] if call.startswith("GET ")]
    assert any(call.endswith(CONSOLE) for call in gets)
    assert any(call.endswith(ANALYTICS) for call in gets)
    assert any(call.endswith(SCANS + "?limit=6") for call in gets)  # recent list stays bounded


# ---- Live vs batch separation ------------------------------------------------------------------


def test_live_and_batch_sections_stay_separate_and_use_their_own_numbers() -> None:
    html = _render(_console())

    # Live: from /console/summary history.
    assert _stat(html, "Live scans")[0] == "485"
    assert "Live Scan Decisions" in html and "Live Prompt Scans" in html
    # Batch: from /analytics/summary scans, untouched by the live total.
    batch_value, batch_foot = _stat(html, "Batch Evaluation Scans")
    assert batch_value == "7"
    assert "separate from live prompt scans" in batch_foot
    assert "Recent Batch Evaluation Scans" in html
    assert "Batch Evaluation Activity (14 days)" in html
    # No cross-contamination between the two populations: batch total is not the live total.
    assert batch_value != _stat(html, "Live scans")[0]
    assert _stat(html, "Avg Detection Rate")[0] == "91.00%"


def test_batch_cards_do_not_use_live_wording_for_their_numbers() -> None:
    html = _render(_console())

    assert "fusion recall, batch evaluation only" in html
    assert "Batch Evaluation Scans per Day" in html


# ---- Mode reporting and quantum status ---------------------------------------------------------


def test_requested_executed_and_fulfilled_mode_reporting_is_preserved() -> None:
    html = _render(_console())

    assert "ml 150" in _kv(html, "Executed mode") and "hybrid 50" in _kv(html, "Executed mode")
    assert "auto 120" in _kv(html, "Requested mode") and "hybrid 80" in _kv(html, "Requested mode")
    assert _stat(html, "Mode not honoured")[0] == "7"
    assert "requested mode could not run" in _stat(html, "Mode not honoured")[1]
    assert _stat(html, "Quantum contributed")[0] == "12"
    assert _kv(html, "Quantum backend that ran") == "local-simulator 12"


def test_quantum_status_is_honestly_simulator_only() -> None:
    status = _kv(_render(_console()), "Quantum execution")

    assert status.startswith("simulator only")
    assert "no quantum hardware" in status
    assert "2 of 3 simulator backends available" in status
    assert "Local simulator" in status and "PennyLane simulator" in status
    assert "Qiskit Aer simulator" not in status  # unavailable backends are not advertised


def test_quantum_status_never_claims_simulator_only_when_hardware_is_reported() -> None:
    quantum = {"scan_backends": _backends(hardware=True), "capability": {"local_simulator": True}}
    status = _kv(_render(_console(quantum=quantum)), "Quantum execution")

    assert "simulator only" not in status
    assert "hardware backend reported" in status


@pytest.mark.parametrize("quantum", [None, {}, {"scan_backends": "nope"}])
def test_quantum_status_not_reported_is_said_plainly(quantum: Any) -> None:
    status = _kv(_render(_console(quantum=quantum)), "Quantum execution")

    assert status == "not reported by the server"


def test_no_simulator_backend_available_is_said_plainly() -> None:
    backends = [
        {
            "id": "local-simulator",
            "label": "Local simulator",
            "available": False,
            "is_hardware": False,
        }
    ]
    status = _kv(_render(_console(quantum={"scan_backends": backends})), "Quantum execution")

    assert "no simulator backend available" in status
