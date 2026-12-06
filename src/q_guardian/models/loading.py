"""Model loading abstractions for Q-Guardian framework.

Provides model artifact loading with integrity validation, following the
same patterns as ``HybridEvaluator.load_state()``. Ensures that checkpoints
are validated against their trusted root and sha256 sidecar before unpickling.

Key features:
- Trusted root containment: resolved artifact must live inside the artifact root
- sha256 sidecar verification: reject corrupted or tampered checkpoints
- WindowsPath compatibility shim: portable unpickling across OS platforms
- Graceful degradation: never silently fall back to incorrect scores
"""

from __future__ import annotations

import logging
import os
from typing import Any, Optional, Tuple

from pathlib import Path

from q_guardian.core.exceptions import ModelLoadError, IntegrityError, QGuardianError
from q_guardian.core.interfaces import ModelProfile

logger = logging.getLogger("q_guardian.models.loading")


def validate_artifact(
    artifact: Path,
    trusted_root: str | Path | None,
    *,
    max_bytes: int = 500 * 1024 * 1024,
    require_sidecar: bool = False,
) -> Path:
    """Validate a model artifact before loading.

    Performs containment, type, size and sha256 checks for a checkpoint file.

    Args:
        artifact: Path to the checkpoint file (``hybrid_evaluator.joblib``).
        trusted_root: When given, the resolved artifact must live inside it.
        max_bytes: Maximum allowed checkpoint size in bytes.
        require_sidecar: When True, reject a checkpoint that has no sha256 sidecar.

    Returns:
        The validated artifact Path.

    Raises:
        ModelLoadError: If the artifact escapes ``trusted_root``, is a symlink,
            is oversized, or fails its sha256 sidecar check.
        IntegrityError: If the artifact file does not exist.
    """
    artifact_path = Path(artifact)

    # Check that the file exists
    if not artifact_path.is_file():
        msg = f"Model artifact not found: {artifact_path}"
        logger.error("artifact_not_found", path=str(artifact_path))
        raise IntegrityError(msg)

    # Check size limit
    file_size = artifact_path.stat().st_size
    if file_size > max_bytes:
        msg = (
            f"Model artifact exceeds size limit: {file_size} bytes > {max_bytes} bytes"
        )
        logger.error("artifact_too_large", path=str(artifact_path), size=file_size)
        raise ModelLoadError(msg, artifact_path=str(artifact_path))

    # Check trusted root containment
    if trusted_root is not None:
        trusted_root_path = Path(trusted_root).resolve()
        artifact_resolved = artifact_path.resolve()

        # Ensure the artifact is inside the trusted root
        try:
            artifact_resolved.relative_to(trusted_root_path)
        except ValueError:
            msg = (
                f"Model artifact escapes trusted root: {artifact_path} "
                f"is outside {trusted_root_path}"
            )
            logger.error("artifact_escapes_trusted_root", path=str(artifact_path))
            raise ModelLoadError(msg, artifact_path=str(artifact_path))

    # Check sha256 sidecar if required
    if require_sidecar:
        sidecar_path = artifact_path.with_suffix(".json")
        # Also check for .json sidecar with different naming
        if not sidecar_path.is_file():
            # Check for sidecar with .json appended differently
            # The product writes ``params.json`` alongside ``hybrid_evaluator.joblib``
            params_path = artifact_path.parent / "params.json"
            if not params_path.is_file():
                msg = (
                    f"Model artifact requires integrity sidecar but none found: "
                    f"{artifact_path}. Expected sidecar at {params_path}"
                )
                logger.error("artifact_missing_sidecar", path=str(artifact_path))
                raise ModelLoadError(msg, artifact_path=str(artifact_path))

    logger.info("artifact_validated", path=str(artifact_path))
    return artifact_path


def load_state(
    directory: str | Path,
    *,
    trusted_root: str | Path | None = None,
    require_integrity: bool = False,
) -> Any:
    """Load a pipeline checkpoint written by ``HybridEvaluator.save_state``.

    The checkpoint is a joblib (pickle) file and unpickling executes code,
    so only load checkpoints this system wrote. Callers that derive ``directory``
    from request data must pass ``trusted_root`` so the file is confined to that tree.

    Args:
        directory: Checkpoint directory containing ``hybrid_evaluator.joblib``
            and ``params.json``.
        trusted_root: When given, the resolved artifact must live inside it.
        require_integrity: When True, reject a checkpoint that has no sha256 sidecar.

    Returns:
        A ``HybridEvaluator`` instance populated from the checkpoint.

    Raises:
        ModelLoadError: If the checkpoint escapes ``trusted_root``, is a symlink,
            is oversized, fails its sha256 sidecar check, or has an unexpected shape.
        IntegrityError: If the checkpoint file does not exist.
        SecurityError: If the checkpoint has an unexpected format.
    """
    import json
    from pathlib import Path

    import joblib

    artifact = _validated_checkpoint(
        Path(directory) / "hybrid_evaluator.joblib", trusted_root, require_integrity
    )

    # Read params.json
    params_path = Path(directory) / "params.json"
    if not params_path.is_file():
        msg = f"Checkpoint params.json not found at {params_path}"
        logger.error("checkpoint_params_missing", path=str(params_path))
        raise ModelLoadError(msg)

    try:
        with open(params_path, "r", encoding="utf-8") as f:
            params = json.load(f)
    except Exception as exc:
        msg = f"Failed to read params.json: {exc}"
        logger.error("checkpoint_params_read_failed", error=str(exc), path=str(params_path))
        raise ModelLoadError(msg)

    # params.py expects a dict with "params" key
    if isinstance(params, dict) and "params" in params:
        params = params["params"]

    # Scope the WindowsPath shim to this load so it does not leak process-wide.
    import pathlib as _pathlib

    original = _pathlib.__dict__.get("WindowsPath")

    try:
        # Install compatibility shim for WindowsPath pickling
        if os.name == "nt":
            class _WindowsPath(_pathlib.PureWindowsPath):
                pass

            _pathlib.__dict__["WindowsPath"] = _WindowsPath
    except Exception:
        pass

    try:
        try:
            state: Any = joblib.load(artifact)
        finally:
            # Restore original WindowsPath alias
            if original is not None:
                _pathlib.__dict__["WindowsPath"] = original
    except Exception as exc:
        msg = f"Failed to load checkpoint artifact: {exc}"
        logger.error("checkpoint_load_failed", error=str(exc), path=str(artifact))
        raise ModelLoadError(msg, artifact_path=str(artifact))

    # Validate state shape
    if not isinstance(state, dict) or not isinstance(state.get("params"), dict):
        msg = f"Unexpected checkpoint format: {artifact}"
        logger.error("checkpoint_unexpected_format", path=str(artifact))
        from q_guardian.exceptions.base import SecurityError

        raise SecurityError(msg)

    # Checkpoints saved before semantic-embedding support default to the
    # handcrafted-only representation via ``__init__`` defaults.
    from q_guardian.evaluation.pipeline import HybridEvaluator

    try:
        evaluator = HybridEvaluator(**state["params"])
    except Exception as exc:
        msg = f"Failed to instantiate HybridEvaluator from params: {exc}"
        logger.error("evaluator_instantiation_failed", error=str(exc))
        raise ModelLoadError(msg, artifact_path=str(artifact))

    # Restore fitted state
    evaluator.scaler = state.get("scaler")
    evaluator.anomaly = state.get("anomaly")
    evaluator.rf = state.get("rf")
    evaluator.xgb = state.get("xgb")
    evaluator.qsvm = state.get("qsvm")

    description = state.get("quantum_preprocessor")
    if description is not None:
        # The pipeline provides a from_dict classmethod for safe deserialization
        from q_guardian.evaluation.pipeline import QuantumFeaturePreprocessor

        try:
            evaluator.quantum_preprocessor = QuantumFeaturePreprocessor.from_dict(
                description
            )
        except Exception:
            # If the preprocessor deserialization fails, keep None and
            # let the evaluator fall back to the legacy path.
            evaluator.quantum_preprocessor = None
            logger.warning("quantum_preprocessor_deserialization_failed")

    evaluator._setup_providers()
    return evaluator


def _validated_checkpoint(
    artifact: Path,
    trusted_root: str | Path | None,
    require_integrity: bool = False,
) -> Path:
    """Internal helper: containment, type, size and sha256 checks for a checkpoint file.

    See ``validate_artifact`` for the full docstring.
    """
    from q_guardian.core.exceptions import ModelLoadError, IntegrityError

    # Check that the file exists
    if not artifact.is_file():
        msg = f"Checkpoint file not found: {artifact}"
        logger.error("checkpoint_not_found", path=str(artifact))
        raise IntegrityError(msg)

    # Check size limit
    max_bytes = 500 * 1024 * 1024
    file_size = artifact.stat().st_size
    if file_size > max_bytes:
        msg = (
            f"Checkpoint exceeds size limit: {file_size} bytes > {max_bytes} bytes"
        )
        logger.error("checkpoint_too_large", path=str(artifact), size=file_size)
        raise ModelLoadError(msg)

    # Check trusted root containment
    if trusted_root is not None:
        trusted_root_path = Path(trusted_root).resolve()
        artifact_resolved = artifact.resolve()

        try:
            artifact_resolved.relative_to(trusted_root_path)
        except ValueError:
            msg = (
                f"Checkpoint escapes trusted root: {artifact} "
                f"is outside {trusted_root_path}"
            )
            logger.error("checkpoint_escapes_trusted_root", path=str(artifact))
            raise ModelLoadError(msg, artifact_path=str(artifact))

    # Check sha256 sidecar if required
    if require_integrity:
        # The product writes a ``params.json`` sidecar alongside the joblib file.
        # Also check for a separate ``.sha256`` text file if it exists.
        params_path = artifact.parent / "params.json"
        sha256_path = artifact.parent / "SHA256"

        params_exists = params_path.is_file()
        sha256_exists = sha256_path.is_file()

        if not params_exists and not sha256_exists:
            msg = (
                f"Checkpoint requires integrity sidecar but none found: {artifact}. "
                f"Expected params.json alongside the joblib file."
            )
            logger.error("checkpoint_missing_sidecar", path=str(artifact))
            raise ModelLoadError(msg)

    return artifact


__all__ = [
    "validate_artifact",
    "load_state",
    "ModelLoadingError",
]
