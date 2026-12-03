"""Phase 7: scan records state their method, partial scoring and quantum state.

The Phase 7 report noted that a ``cv`` scan "works as coded, but the UI and record should state
that it retrains on the evaluation pool": a cv result on a training run could be read as an
evaluation of that run's saved model. The record projection also dropped ``partial_scoring`` and
``quantum_status`` (P7-D6/P7-D5), so neither reached the API or the console.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from q_guardian.api.services.scan_service import _method

JS = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"


def test_method_distinguishes_retraining_from_saved_model_scoring() -> None:
    cv = _method("cv", "run-a")
    assert "fresh model is trained on each fold" in cv
    assert "does not evaluate a saved model of 'run-a'" in cv
    saved = _method("model_eval", "run-a")
    assert "saved model of training run 'run-a'" in saved
    assert "No retraining" in saved


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_scan_detail_shows_method_partial_scoring_and_incompatible_quantum() -> None:
    scan = {
        "scan_id": "s1",
        "status": "succeeded",
        "scan_type": "model_eval",
        "method": "Scored the saved model of training run 'r'.",
        "partial_scoring": {
            "qsvm": {"scored_samples": 30, "total_samples": 40, "exclusion_reasons": {}}
        },
        "quantum_status": {"state": "incompatible", "reason": "<b>missing input_range</b>"},
        "verdict": {"level": "review"},
        "metrics": {},
        "dataset": {},
        "scores_summary": {},
    }
    script = (
        "global.window = {};"
        f"require({json.dumps(str(JS / 'ui.js'))});"
        "window.QG.api = { endpoints: { scans: '/scans' },"
        " get: async () => ({ data: " + json.dumps(scan) + " }),"
        " data: (p) => p.data };"
        f"require({json.dumps(str(JS / 'views' / 'scan_history.js'))});"
        "const el = { innerHTML: '', querySelector: () => null };"
        "const view = window.QG.views.scan_history;"
        "(async () => { await view.render(el, { id: 's1' });"
        " console.log(JSON.stringify(el.innerHTML)); })()"
        ".catch((e) => { console.error(e); process.exit(1); });"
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
    html = json.loads(result.stdout.strip().splitlines()[-1])
    assert "Scored the saved model of training run" in html
    assert "qsvm: 30 of 40 samples" in html
    assert "Quantum provider not used" in html
    assert "<b>missing" not in html  # server-supplied reason stays escaped
