"""F-21: every pickle/joblib load path is validated, and malicious artifacts are refused.

pickle/joblib is never safe for untrusted input. These tests prove the guards
(containment, symlink, size, sha256 sidecar, shape, restricted globals) fire; they do
not claim the formats are safe.
"""

from __future__ import annotations

import os
import pickle
import sys
from pathlib import Path
from types import SimpleNamespace

import joblib
import numpy as np
import pytest

from q_guardian.exceptions.base import SecurityError
from q_guardian.security.artifact_integrity import (
    restricted_pickle_load,
    validate_artifact,
    write_sidecar,
)

_SENTINEL = "f21_pwned"


def _pwn() -> None:
    os.environ[_SENTINEL] = "1"


class _Evil:
    def __reduce__(self):
        return (_pwn, ())


def _can_symlink(tmp_path: Path) -> bool:
    try:
        (tmp_path / "t").symlink_to(tmp_path)
    except (OSError, NotImplementedError):
        return False
    return True


def test_tampered_artifact_refused_before_unpickling(tmp_path: Path) -> None:
    good = tmp_path / "m.joblib"
    joblib.dump({"a": 1}, good)
    write_sidecar(good)
    good.write_bytes(pickle.dumps(_Evil()))  # swap after sidecar written
    with pytest.raises(SecurityError, match="integrity"):
        validate_artifact(good, tmp_path)
    assert _SENTINEL not in os.environ


def test_missing_sidecar_refused_when_required(tmp_path: Path) -> None:
    p = tmp_path / "m.joblib"
    joblib.dump(1, p)
    with pytest.raises(SecurityError, match="sidecar"):
        validate_artifact(p, tmp_path, require_sidecar=True)


def test_path_traversal_and_oversize(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "x.joblib"
    joblib.dump(1, outside)
    with pytest.raises(SecurityError, match="escapes"):
        validate_artifact(root / ".." / "x.joblib", root)
    inside = root / "m.joblib"
    joblib.dump(list(range(100)), inside)
    with pytest.raises(SecurityError, match="too large"):
        validate_artifact(inside, root, max_bytes=5)


def test_directory_is_not_a_regular_file(tmp_path: Path) -> None:
    d = tmp_path / "m.joblib"
    d.mkdir()
    with pytest.raises(SecurityError, match="regular file"):
        validate_artifact(d, tmp_path)


def test_symlink_artifact_refused(tmp_path: Path) -> None:
    if not _can_symlink(tmp_path):
        pytest.skip("symlinks unavailable (needs Developer Mode/admin on Windows)")
    real = tmp_path / "real.joblib"
    joblib.dump(1, real)
    link = tmp_path / "link.joblib"
    link.symlink_to(real)
    with pytest.raises(SecurityError, match="symlink"):
        validate_artifact(link, tmp_path)


def test_restricted_loader_blocks_reduce_gadget(tmp_path: Path) -> None:
    p = tmp_path / "evil.pkl"
    p.write_bytes(pickle.dumps(_Evil()))
    with pytest.raises(SecurityError, match="Blocked pickle global"):
        restricted_pickle_load(p, tmp_path)
    assert _SENTINEL not in os.environ


def test_restricted_loader_blocks_os_system(tmp_path: Path) -> None:
    class _Sys:
        def __reduce__(self):
            return (os.system, ("echo pwn",))

    p = tmp_path / "evil2.pkl"
    p.write_bytes(pickle.dumps(_Sys()))
    with pytest.raises(SecurityError, match="Blocked pickle global"):
        restricted_pickle_load(p, tmp_path)


def test_restricted_loader_accepts_real_sklearn_and_numpy(tmp_path: Path) -> None:
    from sklearn.preprocessing import StandardScaler

    sc = StandardScaler().fit(np.arange(10, dtype=float).reshape(-1, 1))
    p = tmp_path / "sc.pkl"
    p.write_bytes(pickle.dumps(sc))
    write_sidecar(p)
    out = restricted_pickle_load(p, tmp_path)
    assert isinstance(out, StandardScaler) and out.mean_[0] == pytest.approx(4.5)


# ── HybridEvaluator.load_state (scan API, training evaluate/resume) ──


def test_load_state_rejects_tampered_checkpoint(tmp_path: Path) -> None:
    from q_guardian.evaluation.pipeline import CHECKPOINT_FILE, HybridEvaluator

    cp = tmp_path / CHECKPOINT_FILE
    joblib.dump({"params": {}}, cp)
    write_sidecar(cp)
    cp.write_bytes(pickle.dumps(_Evil()))
    with pytest.raises(SecurityError, match="integrity"):
        HybridEvaluator.load_state(tmp_path, trusted_root=tmp_path)
    assert _SENTINEL not in os.environ


def test_load_state_strict_requires_sidecar_and_confinement(tmp_path: Path) -> None:
    from q_guardian.evaluation.pipeline import CHECKPOINT_FILE, HybridEvaluator

    other = tmp_path / "other"
    other.mkdir()
    joblib.dump({"params": {}}, other / CHECKPOINT_FILE)
    with pytest.raises(SecurityError, match="sidecar"):
        HybridEvaluator.load_state(other, trusted_root=other, require_integrity=True)
    with pytest.raises(SecurityError, match="escapes"):
        HybridEvaluator.load_state(other, trusted_root=tmp_path / "elsewhere")


def test_load_state_rejects_wrong_shape(tmp_path: Path) -> None:
    from q_guardian.evaluation.pipeline import CHECKPOINT_FILE, HybridEvaluator

    cp = tmp_path / CHECKPOINT_FILE
    joblib.dump(["not", "a", "dict"], cp)
    write_sidecar(cp)
    with pytest.raises(SecurityError, match="Unexpected checkpoint format"):
        HybridEvaluator.load_state(tmp_path, trusted_root=tmp_path)


def _evil_checkpoint(directory: Path, *, sidecar: str) -> None:
    """Write a malicious hybrid_evaluator.joblib; ``sidecar`` is none|stale."""
    from q_guardian.evaluation.pipeline import CHECKPOINT_FILE

    directory.mkdir(parents=True, exist_ok=True)
    artifact = directory / CHECKPOINT_FILE
    if sidecar == "stale":
        joblib.dump({"params": {}}, artifact)
        write_sidecar(artifact)
    artifact.write_bytes(pickle.dumps(_Evil()))


def test_evaluate_pipeline_refuses_unsigned_or_tampered_checkpoint(tmp_path: Path) -> None:
    """training/evaluate.py must never unpickle an unsigned or swapped checkpoint."""
    from q_guardian.training.evaluate import EvaluationPipeline

    for kind in ("none", "stale"):
        cp = tmp_path / kind
        _evil_checkpoint(cp, sidecar=kind)
        with pytest.raises(SecurityError):
            EvaluationPipeline._load_evaluator(cp)
    assert _SENTINEL not in os.environ


def test_train_resume_refuses_unsigned_or_tampered_checkpoint(tmp_path: Path) -> None:
    """training/train.py --resume must never unpickle an unsigned or swapped checkpoint."""
    import json

    from q_guardian.evaluation.pipeline import HybridEvaluator
    from q_guardian.training.config import (
        DatasetGroupConfig,
        TrainingPipelineConfig,
    )
    from q_guardian.training.train import TrainingPipeline

    config = TrainingPipelineConfig(
        datasets=DatasetGroupConfig(train=["x"], validation=["x"], test=[], external_eval=[])
    )
    for kind in ("none", "stale"):
        run_dir = tmp_path / kind
        _evil_checkpoint(run_dir / "model", sidecar=kind)
        (run_dir / "model" / "params.json").write_text(
            json.dumps(config.evaluator_kwargs()), encoding="utf-8"
        )
        with pytest.raises(SecurityError):
            TrainingPipeline(evaluator_factory=HybridEvaluator)._resume_training(
                config,
                SimpleNamespace(validation=[]),
                run_dir,
                run_dir / "model",  # type: ignore[arg-type]
            )
    assert _SENTINEL not in os.environ


# ── ml.storage.ModelStorage ──


def _meta(storage_path: Path, name: str = "m"):
    from q_guardian.ml.data import ModelMetadata
    from q_guardian.ml.enums import ModelBackend, ModelType

    return ModelMetadata(
        name=name, model_type=ModelType.CLASSIFICATION, backend=ModelBackend.SKLEARN
    )


def test_model_storage_roundtrip_and_tamper(tmp_path: Path) -> None:
    from q_guardian.ml.storage import ModelStorage

    st = ModelStorage(tmp_path)
    meta = _meta(tmp_path)
    path = Path(st.save({"w": [1, 2]}, meta))
    assert (path.parent / f"{path.name}.sha256").is_file()
    assert st.load(meta) == {"w": [1, 2]}
    path.write_bytes(pickle.dumps(_Evil()))
    with pytest.raises(SecurityError, match="integrity"):
        st.load(meta)
    assert _SENTINEL not in os.environ


def test_model_storage_refuses_unsigned_and_outside(tmp_path: Path) -> None:
    from q_guardian.ml.storage import ModelStorage

    st = ModelStorage(tmp_path / "store")
    meta = _meta(tmp_path)
    dropped = tmp_path / "store" / "m" / "m_v1.joblib"
    dropped.parent.mkdir(parents=True)
    dropped.write_bytes(pickle.dumps(_Evil()))
    meta.artifact_path = str(dropped)
    with pytest.raises(SecurityError, match="sidecar"):
        st.load(meta)
    outside = tmp_path / "evil.joblib"
    outside.write_bytes(pickle.dumps(_Evil()))
    meta.artifact_path = str(outside)
    with pytest.raises(SecurityError):
        st.load(meta)
    assert _SENTINEL not in os.environ


# ── scripts: pickle-free caches ──


def test_script_cache_loader_never_enables_pickle(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "ml"))
    try:
        import _safe_io
    finally:
        sys.path.pop(0)
    np.savez(tmp_path / "ok.safe.npz", texts=np.array(["a", "bb"]), x=np.zeros(2))
    assert list(_safe_io.load_cache(tmp_path, "ok")["texts"]) == ["a", "bb"]
    np.savez(tmp_path / "bad.safe.npz", texts=np.array(["x", None], dtype=object))
    with pytest.raises(ValueError, match="allow_pickle"):
        _safe_io.load_cache(tmp_path, "bad")
    assert _SENTINEL not in os.environ
    with pytest.raises(FileNotFoundError, match="--migrate"):
        _safe_io.load_cache(tmp_path, "absent")


def test_experiment_npz_loader_never_unpickles_legacy_object_arrays(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "ml"))
    try:
        import _safe_io
    finally:
        sys.path.pop(0)
    np.savez(tmp_path / "new.npz", texts=np.array(["a", "b"], dtype=str), x=np.zeros(2))
    assert list(_safe_io.load_npz(tmp_path / "new.npz")["texts"]) == ["a", "b"]
    # legacy: object array that, if unpickled, would run code
    np.savez(tmp_path / "old.npz", texts=np.array([_Evil()], dtype=object))
    with pytest.raises(FileNotFoundError, match="--migrate"):
        _safe_io.load_npz(tmp_path / "old.npz")
    assert _SENTINEL not in os.environ
    # a migrated sibling is used instead of the legacy file
    np.savez(tmp_path / "old.safe.npz", texts=np.array(["ok"]))
    assert list(_safe_io.load_npz(tmp_path / "old.npz")["texts"]) == ["ok"]
    assert _SENTINEL not in os.environ


def test_no_unguarded_pickle_loads_remain() -> None:
    """Inventory guard: any new load site must be added here deliberately."""
    import re

    root = Path(__file__).resolve().parents[2]
    pat = re.compile(r"joblib\.load\(|pickle\.loads?\(|allow_pickle\s*=\s*True")
    found = {}
    for base in ("src", "scripts", "examples", "experiments"):
        for p in (root / base).rglob("*.py"):
            n = len(pat.findall(p.read_text(encoding="utf-8", errors="ignore")))
            if n:
                found[p.relative_to(root).as_posix()] = n
    # G-11: runtime loaders no longer call joblib.load directly; they all go through the single
    # restricted, allowlisted loader in security/artifact_integrity.py.
    assert found == {
        "src/q_guardian/security/artifact_integrity.py": 1,  # the one restricted loader
        "scripts/ml/_safe_io.py": 2,  # validated checkpoint load + explicit --migrate
    }, found
    assert SimpleNamespace  # keep import used


# ── authenticated sidecars (HMAC) and research-script strictness ──


def test_hmac_sidecar_rejects_forged_checksum_when_key_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone who can write the artifact AND a matching checksum still cannot pass."""
    from q_guardian.security.artifact_integrity import SIGNING_KEY_ENV, sha256_file, sidecar_path

    monkeypatch.setenv(SIGNING_KEY_ENV, "operator-secret-key")
    good = tmp_path / "m.joblib"
    joblib.dump({"a": 1}, good)
    write_sidecar(good)
    assert validate_artifact(good, tmp_path) == good.resolve()
    # attacker swaps the artifact and recomputes a plain checksum sidecar
    good.write_bytes(pickle.dumps(_Evil()))
    sidecar_path(good).write_text(sha256_file(good), encoding="ascii")
    with pytest.raises(SecurityError, match="signature"):
        validate_artifact(good, tmp_path)
    # attacker signs with the wrong key
    monkeypatch.setenv(SIGNING_KEY_ENV, "attacker-key")
    write_sidecar(good)
    monkeypatch.setenv(SIGNING_KEY_ENV, "operator-secret-key")
    with pytest.raises(SecurityError, match="signature"):
        validate_artifact(good, tmp_path)
    assert _SENTINEL not in os.environ


def test_unsigned_sidecar_still_accepted_without_a_configured_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from q_guardian.security.artifact_integrity import SIGNING_KEY_ENV

    monkeypatch.delenv(SIGNING_KEY_ENV, raising=False)
    p = tmp_path / "m.joblib"
    joblib.dump(1, p)
    write_sidecar(p)
    assert validate_artifact(p, tmp_path, require_sidecar=True) == p.resolve()


def test_research_script_checkpoint_loader_requires_a_sidecar(tmp_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "ml"))
    try:
        import _safe_io
    finally:
        sys.path.pop(0)
    (tmp_path / "hybrid_evaluator.joblib").write_bytes(pickle.dumps(_Evil()))
    with pytest.raises(SecurityError, match="sidecar"):
        _safe_io.load_checkpoint_state(tmp_path)
    assert _SENTINEL not in os.environ
    joblib.dump({"params": {}}, tmp_path / "hybrid_evaluator.joblib")
    _safe_io.seal(tmp_path)  # explicit operator action
    assert _safe_io.load_checkpoint_state(tmp_path) == {"params": {}}


@pytest.fixture(autouse=True)
def _allowlist_is_orthogonal(monkeypatch):
    """These tests exercise the gadget filter, sidecar and containment checks.

    The trusted-hash allowlist is covered separately by test_g11_trusted_artifacts.py.
    """
    from q_guardian.security import artifact_integrity

    monkeypatch.setattr(artifact_integrity, "is_trusted_hash", lambda _digest: True)
