"""Phase 7 P7-T1: a fresh checkout cannot run the runtime-ML tests.

The trained bundle ``artifacts/training_xgboost_fix/model`` is git-ignored, so 24 tests failed on
every fresh clone. ``scripts/ops/provision_model_bundle.py`` installs a copy only if it matches the
pinned digests; tests marked ``requires_model_bundle`` skip with that instruction when the bundle
is absent, and fail when ``QGUARDIAN_REQUIRE_MODEL_BUNDLE=1``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from scripts.ops import provision_model_bundle as pmb


def _fake_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tamper: bool = False) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    contents = {"hybrid_evaluator.joblib": b"model-bytes", "params.json": b'{"quantum": false}'}
    for name, data in contents.items():
        (source / name).write_bytes(data)
    pinned = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
    monkeypatch.setattr(pmb, "PINNED_SHA256", pinned)
    if tamper:
        (source / "params.json").write_bytes(b'{"quantum": true}')
    return source


def test_provision_copies_a_matching_bundle_and_writes_the_sidecar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path, monkeypatch)
    target = tmp_path / "root" / pmb.BUNDLE_LABEL
    assert pmb.main(["--source", str(source), "--target", str(target)]) == 0
    assert pmb.verify(target) == []
    assert (target / pmb.SIDECAR).read_text(encoding="ascii") == pmb.PINNED_SHA256[
        "hybrid_evaluator.joblib"
    ]
    assert pmb.main(["--check", "--target", str(target)]) == 0


def test_provision_refuses_a_tampered_source_and_leaves_no_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path, monkeypatch, tamper=True)
    target = tmp_path / "root" / pmb.BUNDLE_LABEL
    with pytest.raises(SystemExit, match=r"params\.json: sha256"):
        pmb.main(["--source", str(source), "--target", str(target)])
    assert not target.exists()


def test_check_reports_a_missing_bundle(tmp_path: Path) -> None:
    assert pmb.main(["--check", "--target", str(tmp_path / "absent")]) == 1


def test_pinned_digests_match_the_documented_verified_bundle() -> None:
    assert pmb.PINNED_SHA256["hybrid_evaluator.joblib"].startswith("5c1cc2df")
    assert Path("artifacts", "training_xgboost_fix", "model") == pmb.BUNDLE_LABEL
