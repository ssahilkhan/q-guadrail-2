"""Quantum view: fusion strategies are shown with their real status and scan usage, and a failed
request is an error with Retry rather than an empty page.

Run for real under node (see ``ui_harness``) against payloads shaped like
``GET /api/v1/console/models``; ``tests/integration/test_fusion_strategy_honesty.py`` pins that
shape on the backend side.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from .ui_harness import failure, ok, requires_node, run_view

pytestmark = requires_node

MODELS = "/api/v1/console/models"
SUMMARY = "/api/v1/console/summary"


def _strategy(key: str, status: str = "implemented", *, used: bool = False, **extra: Any) -> Any:
    return {
        "id": key,
        "label": key.replace("_", " ").title(),
        "status": status,
        "description": f"{key} description",
        "used_by_scans": used,
        **extra,
    }


def _quantum(**overrides: Any) -> dict[str, Any]:
    fusion = {
        "scan_strategy": "weighted_voting",
        "selectable_per_scan": False,
        "note": "Live scans always fuse with 'weighted_voting'; no per-scan selection.",
        "strategies": [
            _strategy("weighted_voting", used=True),
            _strategy("bayesian"),
        ],
    }
    quantum: dict[str, Any] = {
        "backends": [],
        "capability": {"local_simulator": True},
        "fusion_strategies": ["weighted_voting", "bayesian"],
        "fusion": fusion,
    }
    return {**quantum, **overrides}


def _render(quantum: dict[str, Any]) -> str:
    outcome = run_view(
        "quantum",
        {
            "view": "quantum",
            "routes": {MODELS: ok({"ml": {}, "quantum": quantum}), SUMMARY: ok({})},
        },
    )
    html: str = outcome["frames"][-1]["html"]
    return html


def _rows(html: str) -> list[list[str]]:
    """Cells of the fusion table, row by row (tags stripped)."""
    table = html[html.index("Fusion Strategies") :]
    table = table[: table.index("</table>")]
    rows = re.findall(r"<tr>(.*?)</tr>", table, flags=re.S)
    return [
        [
            re.sub(r"<[^>]+>", "", cell).strip()
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        for row in rows
        if "<td" in row
    ]


def test_each_strategy_shows_status_and_whether_scans_use_it() -> None:
    html = _render(_quantum())

    rows = _rows(html)
    assert [row[1] for row in rows] == ["weighted_voting", "bayesian"]
    assert rows[0][2] == "implemented" and rows[0][3] == "yes — live scans use this"
    assert rows[1][2] == "implemented" and rows[1][3] == "no"
    assert "2 implemented; scans use weighted_voting" in html


def test_the_no_selection_note_from_the_server_is_shown() -> None:
    html = _render(_quantum())
    assert "no per-scan selection" in html


def test_reserved_and_broken_strategies_are_not_counted_or_presented_as_working() -> None:
    quantum = _quantum()
    quantum["fusion"]["strategies"] += [
        _strategy("reserved", "interface_only", reason="Interface only - no implementation."),
        _strategy("busted", "unavailable", reason="RuntimeError: cannot initialise"),
    ]
    html = _render(quantum)

    rows = {row[1]: row for row in _rows(html)}
    assert rows["reserved"][2] == "interface only (not executable)"
    assert "no implementation" in rows["reserved"][4]
    assert rows["busted"][2] == "unavailable"
    assert "cannot initialise" in rows["busted"][4]
    assert rows["reserved"][3] == "no" and rows["busted"][3] == "no"
    assert "2 implemented; scans use weighted_voting" in html  # not 4
    assert 'badge-success">interface' not in html


def test_a_server_that_does_not_report_strategy_status_is_not_trusted_to_have_any() -> None:
    quantum = _quantum()
    del quantum["fusion"]
    html = _render(quantum)

    assert "Strategy status was not reported by the server." in html
    assert "live scans use this" not in html
    assert "scans use an unreported strategy" in html


@pytest.mark.parametrize(
    ("response", "kind", "heading", "retry"),
    [
        (failure(401, "Not authenticated"), "unauthenticated", "Session expired (HTTP 401)", False),
        (failure(403, "Forbidden"), "forbidden", "Permission denied (HTTP 403)", False),
        (failure(500, "boom"), "server", "Server error (HTTP 500)", True),
        ({"network": True}, "network", "API unreachable", True),
    ],
)
def test_a_failed_request_is_a_classified_error(
    response: dict[str, Any], kind: str, heading: str, retry: bool
) -> None:
    html = run_view(
        "quantum",
        {
            "view": "quantum",
            "routes": {
                MODELS: response,
                SUMMARY: ok({}),
                "POST /api/v1/auth/refresh": failure(401, "Invalid refresh token"),
            },
        },
    )["frames"][-1]["html"]

    assert re.findall(r'data-error-kind="([^"]+)"', html) == [kind]
    assert f"Could not load quantum status: {heading}" in html
    assert ('data-retry="quantum"' in html) is retry
    assert "Fusion Strategies" not in html


def test_retry_after_a_server_error_recovers() -> None:
    outcome = run_view(
        "quantum",
        {
            "view": "quantum",
            "routes": {
                MODELS: [failure(500, "boom"), ok({"ml": {}, "quantum": _quantum()})],
                SUMMARY: ok({}),
            },
            "steps": [{"click": {"attr": "data-retry", "value": "quantum"}}],
        },
    )
    before, after = (frame["html"] for frame in outcome["frames"][-2:])

    assert 'data-error-kind="server"' in before
    assert "data-error-kind" not in after
    assert "2 implemented; scans use weighted_voting" in after
