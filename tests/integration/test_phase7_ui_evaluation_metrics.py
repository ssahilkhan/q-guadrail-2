"""Phase 7: the Evaluation view listed partial-scoring counts as metric rows.

Commit 1f62c37 said scored_samples/total_samples were kept out of "the normalized metrics and the
UI table", but evaluation.js skipped only support/folds_scored/folds_total, and the test checked
only the Python key set. Scored-sample counts, and the per-provider ``exclusion_reasons`` that
P7-D6 added, rendered as rows of dashes. The view now shows only mean/std statistics and shares
the normalizer's bookkeeping list.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from q_guardian.analytics.normalizer import _BOOKKEEPING_KEYS

JS = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"

REPORT = {
    "cross_validation": {
        "metrics": {
            "qsvm": {
                "f1": {"mean": 0.8, "std": 0.1, "min": 0.7, "max": 0.9},
                "support": 40,
                "folds_scored": 4,
                "folds_total": 5,
                "scored_samples": 30,
                "total_samples": 40,
                "exclusion_reasons": {"timeout": 10},
                "notes": "free text",
            },
            "xgboost": {"roc_auc": {"mean": 0.95, "std": 0.01}},
        }
    }
}


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_only_statistics_become_metric_rows() -> None:
    script = (
        "global.window = {};"
        f"require({json.dumps(str(JS / 'ui.js'))});"
        f"require({json.dumps(str(JS / 'views' / 'evaluation.js'))});"
        f"const rows = window.QG.evaluationMetricRows({json.dumps(REPORT)});"
        "console.log(JSON.stringify(rows.map(r => [r[0].value, r[1], r[2].value])));"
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
    rows = json.loads(result.stdout.strip().splitlines()[-1])
    assert rows == [["qsvm", "f1", "0.8000"], ["xgboost", "roc_auc", "0.9500"]]


def test_view_skip_list_covers_the_normalizer_count_keys() -> None:
    source = (JS / "views" / "evaluation.js").read_text(encoding="utf-8")
    block = re.search(r"var BOOKKEEPING = \{(.*?)\};", source, re.S)
    assert block is not None
    listed = set(re.findall(r"(\w+): true", block.group(1)))
    counts = {"support", "folds_scored", "folds_total", "scored_samples", "total_samples"}
    assert counts <= _BOOKKEEPING_KEYS
    assert counts | {"exclusion_reasons"} <= listed
