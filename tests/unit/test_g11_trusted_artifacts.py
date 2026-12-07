"""G-11: model artifacts load only when trusted, and unpickling is restricted."""

from __future__ import annotations

import os
import pickle
from pathlib import Path

import joblib
import numpy as np
import pytest

from q_guardian.exceptions.base import SecurityError
from q_guardian.security import artifact_integrity as ai


def _write(path: Path, obj: object) -> Path:
    joblib.dump(obj, path)
    ai.write_sidecar(path)
    return path


@pytest.fixture
def untrusted_digest_cleanup():
    before = set(ai.TRUSTED_HASH_ALLOWLIST)
    yield
    ai.TRUSTED_HASH_ALLOWLIST.clear()
    ai.TRUSTED_HASH_ALLOWLIST.update(before)


def test_unlisted_artifact_is_rejected(tmp_path: Path, untrusted_digest_cleanup) -> None:
    artifact = tmp_path / "model.joblib"
    joblib.dump({"w": np.arange(3)}, artifact)  # no sidecar written => digest never auto-trusted
    with pytest.raises(SecurityError, match="trusted allowlist"):
        ai.restricted_pickle_load(artifact, tmp_path)


def test_trusted_artifact_round_trips(tmp_path: Path, untrusted_digest_cleanup) -> None:
    artifact = tmp_path / "model.joblib"
    joblib.dump({"w": np.arange(3)}, artifact)
    ai.add_trusted_hash(ai.sha256_file(artifact))
    loaded = ai.restricted_pickle_load(artifact, tmp_path)
    assert list(loaded["w"]) == [0, 1, 2]


def test_malicious_pickle_is_blocked_even_if_hash_is_trusted(
    tmp_path: Path, untrusted_digest_cleanup
) -> None:
    class Evil:
        def __reduce__(self):  # pragma: no cover - executed only if the guard fails
            return (os.system, ("echo pwned",))

    artifact = tmp_path / "evil.joblib"
    artifact.write_bytes(pickle.dumps(Evil()))
    ai.add_trusted_hash(ai.sha256_file(artifact))
    with pytest.raises(SecurityError, match="Blocked pickle global"):
        ai.restricted_pickle_load(artifact, tmp_path)


def test_tampered_artifact_fails_sidecar(tmp_path: Path, untrusted_digest_cleanup) -> None:
    artifact = _write(tmp_path / "model.joblib", {"w": np.arange(3)})
    artifact.write_bytes(artifact.read_bytes() + b"x")
    ai.add_trusted_hash(ai.sha256_file(artifact))
    with pytest.raises(SecurityError, match="integrity"):
        ai.restricted_pickle_load(artifact, tmp_path)


def test_artifact_outside_trusted_root_is_rejected(
    tmp_path: Path, untrusted_digest_cleanup
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = _write(tmp_path / "outside.joblib", {"w": 1})
    with pytest.raises(SecurityError):
        ai.restricted_pickle_load(outside, root)


def test_packaged_manifest_covers_shipped_bundles() -> None:
    """Every shipped bundle with a sidecar is listed in the packaged manifest."""
    root = Path(__file__).resolve().parents[2] / "artifacts"
    manifest = ai._read_digests(ai._PACKAGED_MANIFEST)
    found = 0
    for joblib_path in root.glob("*/model/hybrid_evaluator.joblib"):
        if joblib_path.with_name(joblib_path.name + ".sha256").is_file():
            found += 1
            assert ai.sha256_file(joblib_path) in manifest, joblib_path
    if not found:
        pytest.skip("no shipped model bundles in this checkout")
