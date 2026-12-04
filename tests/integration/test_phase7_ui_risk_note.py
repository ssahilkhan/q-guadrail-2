"""Phase 7 P7-R1: the console showed "Risk 0%" for a sub-threshold but non-trivial ML score.

The headline ``risk_score`` comes from rule findings only, so the exfiltration prompt in the
Phase 7 demo (ML 0.41, threshold 0.5, no finding) displayed as 0%. The console now states the
ML score and its threshold next to the headline; no decision or threshold changes.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"

CASES = {
    "near": {"ml_risk_score": 0.41, "ml_detectors": {"hybrid": {"threshold": 0.5}}},
    "far": {"ml_risk_score": 0.1},
    "above": {"ml_risk_score": 0.7, "ml_detectors": {"hybrid": {"threshold": 0.6}}},
    "absent": {},
}


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_ml_risk_note_states_score_threshold_and_proximity() -> None:
    script = (
        "global.window = {};"
        f"require({json.dumps(str(UI / 'ui.js'))});"
        f"const cases = {json.dumps(CASES)};"
        "const out = {};"
        "for (const k of Object.keys(cases)) out[k] = window.QG.ui.mlRiskNote(cases[k]);"
        "console.log(JSON.stringify(out));"
    )
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    notes = json.loads(result.stdout.strip().splitlines()[-1])
    assert notes["near"] == "ML 41% (threshold 50%) — near threshold, below it"
    assert notes["far"] == "ML 10% (threshold 50%)"
    assert notes["above"] == "ML 70% (threshold 60%) — at or above threshold"
    assert notes["absent"] == ""


def test_scanner_and_report_show_the_note_next_to_the_rule_score() -> None:
    scanner = (UI / "views" / "scanner.js").read_text(encoding="utf-8")
    report = (UI / "views" / "detection.js").read_text(encoding="utf-8")
    # Headline risk is derived from all findings (rule and ML), so it is labelled as such; the
    # old "(rule findings)" label was wrong once an ML finding could raise it.
    assert "(from findings)" in scanner and "U.mlRiskNote(" in scanner
    assert "(rule findings)" not in scanner
    assert "U.text(U.mlRiskNote(metadata))" in report
