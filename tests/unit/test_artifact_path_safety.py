"""Run/target names must never resolve outside their artifact root."""

from __future__ import annotations

import json

import pytest

from q_guardian.api.services import artifacts, reporting_service, scan_service, training_service


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv(artifacts.ARTIFACTS_ENV, str(tmp_path))
    # A decoy "run" and "dataset" living OUTSIDE the training/datasets roots.
    decoy = tmp_path / "artifacts" / "evil"
    decoy.mkdir(parents=True)
    (decoy / "training_config.json").write_text(json.dumps({}))
    (decoy / "dataset_manifest.json").write_text(json.dumps({}))
    (tmp_path / "artifacts" / "training").mkdir(parents=True)
    (tmp_path / "artifacts" / "datasets").mkdir(parents=True)
    return tmp_path


BAD = ["../evil", r"..\evil", "..", ".", "", "a/b", "/etc", r"C:\Windows", "x\x00y"]


@pytest.mark.parametrize("name", BAD)
def test_training_resolve_rejects_traversal(root, name):
    assert training_service._resolve_run_dir(name) is None


@pytest.mark.parametrize("name", BAD)
def test_scan_resolvers_reject_traversal(root, name):
    assert scan_service._resolve_run_dir(name) is None
    assert scan_service._resolve_target_dir(name) is None


def test_scan_resolver_still_finds_real_run(root):
    run = root / "artifacts" / "training" / "good-1"
    run.mkdir()
    (run / "training_config.json").write_text("{}")
    assert scan_service._resolve_run_dir("good-1") == run
    assert training_service._resolve_run_dir("good-1") == run


@pytest.mark.parametrize("name", ["..", ".", "...", "../x", "a/b"])
def test_report_safe_name_is_single_component(name):
    safe = reporting_service._safe_name(name)
    assert safe not in {"..", "."} and "/" not in safe and "\\" not in safe
