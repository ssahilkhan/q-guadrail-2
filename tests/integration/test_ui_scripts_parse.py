"""N1: every console script must parse.

Regression: ``views/scans.js`` held ``'... a trained run's saved model ...'``, an unescaped
apostrophe inside a single-quoted string. The file failed to parse, ``QG.views.scans`` was never
defined, the Security Scans route silently fell back to the Dashboard, and every console load
logged a ``SyntaxError`` page error. No Python test loaded the scripts, so nothing caught it.

The console is a dependency-free SPA of classic (non-module) scripts, so ``node --check`` - a parse
only, nothing is executed - is an exact syntax gate for them.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static"
SCRIPTS = sorted((STATIC / "js").rglob("*.js"))
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _check(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(NODE), "--check", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_scripts_were_found() -> None:
    assert len(SCRIPTS) > 20  # a moved directory must not turn the parametrized check into a no-op


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.relative_to(STATIC).as_posix())
def test_console_script_parses(script: Path) -> None:
    result = _check(script)
    assert result.returncode == 0, result.stderr


def test_every_script_loaded_by_the_shell_is_checked() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    loaded = {
        (STATIC / src.split("?")[0]).resolve()
        for src in re.findall(r'<script[^>]+src="([^"]+)"', html)
    }
    assert loaded, "index.html loads no scripts"
    assert loaded <= {p.resolve() for p in SCRIPTS}


def test_the_gate_catches_the_original_defect(tmp_path: Path) -> None:
    """The apostrophe-in-a-single-quoted-string error must fail the check."""
    broken = tmp_path / "broken.js"
    broken.write_text("var s = 'a trained run's saved model';\n", encoding="utf-8")
    assert _check(broken).returncode != 0
    fixed = tmp_path / "fixed.js"
    fixed.write_text("var s = 'a trained run\\'s saved model';\n", encoding="utf-8")
    assert _check(fixed).returncode == 0
