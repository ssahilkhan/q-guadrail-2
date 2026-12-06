"""Quantum Intelligence view: research figures are labelled correctly and live values come from the
right API fields.

Run for real under node (see ``ui_harness``). Pins the release-blocker fixes:

* AUROC is never presented as accuracy; every research figure carries its confidence interval and
  names the artifact it describes (``quantum_model_v2_phase3``, not the other ``quantum_model_v2``);
* the figures equal the verified Phase 3 evaluation record (``comparative_evaluation.json``);
* live participation is read from ``/console/summary`` ``inference`` (as the Quantum page and the
  Dashboard do), the loaded-model state from ``/console/models`` ``quantum.model_status``, and the
  artifact list from ``ml.artifacts``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from .ui_harness import failure, ok, requires_node, run_view

pytestmark = requires_node

MODELS = "/api/v1/console/models"
SUMMARY = "/api/v1/console/summary"
EVIDENCE = (
    Path(__file__).resolve().parents[2]
    / "research"
    / "experiments"
    / "quantum_integration_phase3"
    / "data"
    / "comparative_evaluation.json"
)

INFERENCE = {
    "scans": 200,
    "quantum_contributed": 100,
    "mode_not_fulfilled": 31,
    "quantum_backend_refused": 4,
    "quantum_backend_used": {"local-simulator": 100},
}
ARTIFACTS = [
    {
        "label": "quantum_model_v2_phase3/model",
        "size_bytes": 41853701,
        "integrity_sidecar_present": True,
        "trained_with_quantum": True,
        "referenced_by_registered_detector": True,
    }
]


def _models() -> dict[str, Any]:
    return {
        "ml": {"artifacts": ARTIFACTS},
        "quantum": {
            "backends": [],
            "capability": {"local_simulator": True},
            "provider_initialized": True,
            "model_status": [{"state": "active", "reason": ""}],
            "artifact_trained_with_quantum": ["quantum_model_v2_phase3/model"],
            "scan_backends": [],
            "scan_backend_default": "auto",
            "scan_backend_model_built_with": "local-simulator",
        },
    }


def _render(summary: Any | None = None, *, models: Any | None = None) -> str:
    routes = {
        MODELS: models if models is not None else ok(_models()),
        SUMMARY: summary if summary is not None else ok({"inference": INFERENCE, "quantum": {}}),
    }
    outcome = run_view(
        "quantum_intelligence",
        {"view": "quantum_intelligence", "routes": routes},
        extra_views=("inference_panels",),
    )
    html: str = outcome["frames"][-1]["html"]
    return html


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def _research_table(html: str) -> list[list[str]]:
    section = html[html.index("Research Metrics") :]
    table = section[: section.index("</table>")]
    return [
        [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)
        if "<td" in row
    ]


class TestResearchMetricsLabelling:
    def test_auroc_is_not_called_accuracy(self) -> None:
        text = _text(_render())
        assert "Reported Accuracy" not in text
        assert "AUROC [95% CI]" in text
        assert "Accuracy @ 0.5" in text

    def test_each_row_names_its_artifact_and_confidence_interval(self) -> None:
        rows = {r[0]: r for r in _research_table(_render())}
        assert rows["Classical baseline (ML mode)"][1] == "campaign_model_v2"
        assert rows["QSVM v1 (QML mode)"][1] == "quantum_model_v1"
        assert rows["QSVM v2 (QML mode)"][1] == "quantum_model_v2_phase3"
        assert rows["Hybrid v2 (HYD mode)"][1] == "quantum_model_v2_phase3"
        assert rows["Classical baseline (ML mode)"][2] == "0.923 [0.901, 0.945]"
        assert rows["QSVM v1 (QML mode)"][2] == "0.679 [0.633, 0.723]"
        assert rows["QSVM v2 (QML mode)"][2] == "0.725 [0.681, 0.768]"
        assert rows["Hybrid v2 (HYD mode)"][2] == "0.921 [0.898, 0.943]"

    def test_figures_equal_the_verified_evaluation_record(self) -> None:
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        rows = {r[0]: r for r in _research_table(_render())}
        mapping = {
            "Classical baseline (ML mode)": "classical_ML_baseline",
            "QSVM v1 (QML mode)": "v1_QML",
            "QSVM v2 (QML mode)": "v2_QML",
            "Hybrid v2 (HYD mode)": "v2_HYD",
        }
        for label, key in mapping.items():
            cfg = data["configs"][key]
            lo, hi = cfg["roc_auc_bootstrap95"]
            shown = rows[label]
            assert shown[2] == f"{cfg['roc_auc']:.3f} [{lo:.3f}, {hi:.3f}]"
            assert shown[3] == f"{cfg['accuracy']['value'] * 100:.1f}%"
            assert shown[4] == f"{cfg['recall_tpr']['value'] * 100:.1f}%"
            assert shown[5] == f"{cfg['fpr']['value'] * 100:.1f}%"

    def test_per_set_figures_equal_the_verified_record(self) -> None:
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        html = _render()
        section = html[html.index("by Held-out Set") :]
        table = section[: section.index("</table>")]
        rows = [
            [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
            for r in re.findall(r"<tr>(.*?)</tr>", table, re.S)
            if "<td" in r
        ]
        assert [r[0] for r in rows] == ["jackhhao-test", "deepset-test", "own-test"]
        for name, n, auroc, recall, fpr in (
            (r[0], r[1], r[2], r[3], r[4]) for r in rows
        ):
            entry = data["per_set"][name]["v2_QML"]
            assert n == str(entry["n"])
            assert auroc == f"{entry['roc_auc']:.3f}"
            assert recall == f"{entry['recall_tpr']['value'] * 100:.1f}%"
            assert fpr == f"{entry['fpr']['value'] * 100:.1f}%"

    def test_unverified_figures_and_wrong_model_description_are_gone(self) -> None:
        text = _text(_render())
        for stale in ("0.846", "0.758", "0.691", "32 shots", "input_range", "92%", "73%", "68%"):
            assert stale not in text, stale

    def test_scope_note_separates_the_other_quantum_model_v2(self) -> None:
        text = _text(_render())
        assert "quantum_model_v2_phase3 only" in text
        assert "no verified evaluation record" in text

    def test_no_quantum_advantage_and_simulator_only(self) -> None:
        text = _text(_render())
        assert "no quantum advantage is claimed" in text
        assert "simulator-only" in text
        assert "not statistically demonstrated" in text


class TestLiveValuesComeFromTheRightFields:
    def test_participation_matches_the_summary_inference_block(self) -> None:
        text = _text(_render())
        section = text[text.index("Live Scan Participation") :]
        assert re.search(r"Scans counted\s*200", section)
        assert re.search(r"Scans where quantum contributed\s*100", section)
        assert re.search(r"Mode not honoured\s*31", section)
        assert re.search(r"Quantum backend refused\s*4", section)

    def test_loaded_model_state_comes_from_model_status(self) -> None:
        text = _text(_render())
        step = text[text.index("4. Loaded model quantum state") :][:80]
        assert "active" in step
        assert "unknown" not in step

    def test_artifacts_are_listed_from_ml_artifacts(self) -> None:
        text = _text(_render())
        assert "No model bundles found on disk" not in text
        assert "quantum_model_v2_phase3/model" in text

    def test_participation_is_unavailable_not_zero_when_summary_fails(self) -> None:
        text = _text(_render(summary=failure(500, "boom")))
        assert "Live participation data unavailable" in text
        assert not re.search(r"Scans where quantum contributed\s*0", text)
