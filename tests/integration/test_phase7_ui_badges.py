"""Phase 7 P7-D3: severity (and other) badges rendered as raw markup inside tables.

Reproduction (PHASE7_FINAL_VERIFICATION_REPORT.md): the Scanner's Findings table showed
``<span class="badge badge-high">High</span>`` as text. ``U.table`` escapes bare string cells
- on purpose, because cells such as ``finding.description`` carry attacker-controlled text - and
badge HTML was passed as a bare string. The same mistake was in 8 cells of 7 other views
(detection, rules, models, pipeline, quantum, audit, datasets). The original regression test only
matched capitalised ``*Badge`` helpers, which missed lowercase ``U.badge`` calls and literal badge
markup in the Documentation, Observability and Training views.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"
BADGE_HELPERS = r"(?:U\.[A-Za-z]*[Bb]adge|accessBadge)\("


def test_no_view_passes_badge_html_as_a_bare_table_cell() -> None:
    """A row element that is just badge markup is escaped by U.table; it must be {html: ...}."""
    bare_helper = re.compile(rf"^\s*{BADGE_HELPERS}.*\),\s*$")
    badge_in_value = re.compile(rf"\{{\s*value:\s*{BADGE_HELPERS}")
    raw_badge_cell = re.compile(r"""^\s*(?:[A-Za-z_$][\w$.]*\s*\?\s*)?['"]<span class="badge """)
    offenders = [
        f"{path.name}:{number}"
        for path in sorted((VIEWS / "views").glob("*.js"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if bare_helper.match(line) or badge_in_value.search(line) or raw_badge_cell.match(line)
    ]
    assert offenders == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_table_renders_html_badges_and_still_escapes_text() -> None:
    ui_path = json.dumps(str(VIEWS / "ui.js"))
    script = (
        "global.window = {};"
        f"require({ui_path});"
        + """
    const U = window.QG.ui;
    const hostile = '<img src=x onerror=alert(1)>';
    const html = U.table(['Severity', 'Description'], [
      [{ html: U.severityBadge('high') }, hostile],
      [U.severityBadge('low'), { value: hostile }],
    ]);
    console.log(JSON.stringify(html));
    """
    )
    result = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr
    html = json.loads(result.stdout.strip().splitlines()[-1])
    assert '<span class="badge badge-' in html  # the {html: ...} badge renders as a badge
    assert "&lt;span class=" in html  # a bare badge string is escaped (the original defect)
    assert "<img" not in html  # attacker text stays escaped in both cell forms
