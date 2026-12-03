"""Safe artifact loading for the research scripts (F-21).

* ``load_cache`` reads ``<name>.safe.npz`` with ``allow_pickle=False``. The legacy
  ``<name>.npz`` caches hold an object array of texts, which needs pickle; run
  ``python scripts/ml/_safe_io.py --migrate`` once (operator action, local files this
  repo produced) to write the pickle-free ``.safe.npz`` next to them.
* ``load_checkpoint_state`` validates containment, symlink, size and sha256 sidecar
  before ``joblib.load``. joblib is still pickle: only load checkpoints you produced.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from q_guardian.exceptions.base import SecurityError  # noqa: E402
from q_guardian.security.artifact_integrity import validate_artifact  # noqa: E402

_MAX_NPZ_BYTES = 2 * 1024 * 1024 * 1024


def load_cache(cache_dir: Path, name: str) -> dict[str, np.ndarray]:
    """Load ``<name>.safe.npz`` without pickle; raise with migration advice if absent."""
    path = cache_dir / f"{name}.safe.npz"
    if not path.is_file():
        msg = f"{path} missing. Run: python scripts/ml/_safe_io.py --migrate"
        raise FileNotFoundError(msg)
    resolved = validate_artifact(path, cache_dir, max_bytes=_MAX_NPZ_BYTES, require_sidecar=False)
    with np.load(resolved, allow_pickle=False) as d:
        return {k: d[k] for k in d.files}


def load_npz(path: Path) -> dict[str, np.ndarray]:
    """Pickle-free load of an experiment ``.npz`` cache (pickle never enabled).

    New caches hold plain unicode/numeric arrays and load directly. A legacy cache with an
    object array needs pickle, so it is read through its migrated ``<stem>.safe.npz`` sibling
    (``python scripts/ml/_safe_io.py --migrate``); the legacy file is never unpickled here.
    """
    path = Path(path)
    resolved = validate_artifact(path, path.parent, max_bytes=_MAX_NPZ_BYTES)
    try:
        with np.load(resolved, allow_pickle=False) as d:
            return {k: d[k] for k in d.files}
    except ValueError:
        safe = path.with_name(path.stem + ".safe.npz")
        if not safe.is_file():
            msg = (
                f"{path.name} holds a pickled object array. "
                "Run: python scripts/ml/_safe_io.py --migrate"
            )
            raise FileNotFoundError(msg) from None
        resolved = validate_artifact(safe, path.parent, max_bytes=_MAX_NPZ_BYTES)
        with np.load(resolved, allow_pickle=False) as d:
            return {k: d[k] for k in d.files}


def load_checkpoint_state(checkpoint_dir: Path) -> Any:
    import joblib

    # A sidecar is mandatory: create it once, deliberately, with ``--seal <checkpoint_dir>``.
    artifact = validate_artifact(
        checkpoint_dir / "hybrid_evaluator.joblib", checkpoint_dir, require_sidecar=True
    )
    state = joblib.load(artifact)
    if not isinstance(state, dict) or not isinstance(state.get("params"), dict):
        msg = f"Unexpected checkpoint format: {artifact}"
        raise SecurityError(msg)
    return state


def migrate(cache_dir: Path) -> None:
    """One-time: legacy object-array caches -> pickle-free ``.safe.npz`` (texts as str)."""
    for legacy in sorted(cache_dir.glob("*.npz")):
        if legacy.name.endswith(".safe.npz"):
            continue
        src = validate_artifact(legacy, cache_dir, max_bytes=_MAX_NPZ_BYTES)
        with np.load(src, allow_pickle=True) as d:  # trusted: written by this repo, confined
            out = {k: (d[k].astype(str) if d[k].dtype == object else d[k]) for k in d.files}
        target = legacy.with_name(legacy.stem + ".safe.npz")
        np.savez_compressed(target, **out)
        np.load(target, allow_pickle=False).close()  # prove it is pickle-free
        print(f"migrated {legacy.name} -> {target.name}")


def seal(checkpoint_dir: Path) -> None:
    """Operator action: record the checkpoint's digest (HMAC too when QG_ARTIFACT_HMAC_KEY is set).

    Sealing vouches for the file as it is *now*. Only seal a checkpoint you produced or have
    verified out of band; the sidecar proves integrity afterwards, not who made the file.
    """
    from q_guardian.security.artifact_integrity import write_sidecar

    artifact = validate_artifact(checkpoint_dir / "hybrid_evaluator.joblib", checkpoint_dir)
    write_sidecar(artifact)
    print(f"sealed {artifact}")


if __name__ == "__main__":
    if "--seal" in sys.argv:
        seal(Path(sys.argv[sys.argv.index("--seal") + 1]).resolve())
        sys.exit(0)
    if "--migrate" not in sys.argv:
        sys.exit(__doc__)
    for cache in (
        ROOT / "artifacts" / "experiments" / "training_diversity" / "cache",
        ROOT / "artifacts" / "experiments" / "semantic_features" / "cache",
        ROOT / "artifacts" / "training" / "generalization_experiment" / "cache",
    ):
        if cache.is_dir():
            migrate(cache)
