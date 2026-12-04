"""Inventory of model artifacts on disk, kept separate from what is registered or running.

Three different facts get confused on a dashboard if they share one list:

* **artifact**    a bundle exists on disk (this module). Says nothing about whether it is used.
* **registered**  a detector/classifier is registered on the inference engine.
* **loaded**      a registered detector has actually loaded a model and runs it.

Only the last one is "active". This module reports the first, and reads nothing but the small
``params.json`` descriptor: it never unpickles a bundle, so listing artifacts cannot execute code.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from q_guardian.api.services.artifacts import artifacts_root

if TYPE_CHECKING:
    from pathlib import Path

BUNDLE_FILE = "hybrid_evaluator.joblib"
PARAMS_FILE = "params.json"
_MAX_PARAMS_BYTES = 64 * 1024


def _read_params(path: Path) -> dict[str, Any]:
    """Read the descriptor, bounded in size; any problem yields an empty dict."""
    try:
        if not path.is_file() or path.stat().st_size > _MAX_PARAMS_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def artifact_inventory(registered_dirs: set[Path] | None = None) -> list[dict[str, Any]]:
    """List scan-model bundles under the artifacts root. Not evidence that any is in use.

    Args:
        registered_dirs: Resolved model directories that a registered detector points at; used
            only to flag which bundle the runtime *would* load, never to mark one active.
    """
    registered_dirs = registered_dirs or set()
    base = artifacts_root() / "artifacts"
    items: list[dict[str, Any]] = []
    if not base.is_dir():
        return items
    for model_dir in sorted(base.glob("*/model")):
        bundle = model_dir / BUNDLE_FILE
        if not bundle.is_file():
            continue
        params = _read_params(model_dir / PARAMS_FILE)
        try:
            size = bundle.stat().st_size
        except OSError:
            size = None
        items.append(
            {
                "label": f"{model_dir.parent.name}/model",
                "bundle_present": True,
                "size_bytes": size,
                "integrity_sidecar_present": (model_dir / f"{BUNDLE_FILE}.sha256").is_file(),
                # What the bundle was *trained* with. Whether a quantum provider is actually
                # loaded is a runtime fact, reported under ``runtime`` after the first load.
                "trained_with_quantum": bool(params.get("quantum", False)),
                "referenced_by_registered_detector": model_dir.resolve() in registered_dirs,
            }
        )
    return items


def inference_summary(history: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate how live prompt scans actually ran, from the stored scan records.

    Only live prompt scans (``/analysis/scan``) are counted here. Training and cross-validation
    jobs are a different population and are reported by their own endpoints. Records stored
    before the inference contract existed are counted as ``unrecorded``, never guessed.
    """
    executed: dict[str, int] = {}
    requested: dict[str, int] = {}
    ml_status: dict[str, int] = {}
    unrecorded = 0
    quantum_contributed = 0
    unfulfilled = 0
    backend_used: dict[str, int] = {}
    backend_refused = 0
    for record in history:
        detection = record.get("detection") or {}
        status = str(detection.get("ml_status", "unknown"))
        ml_status[status] = ml_status.get(status, 0) + 1
        inference = record.get("inference")
        if not isinstance(inference, dict):
            unrecorded += 1
            continue
        mode = inference.get("mode") or {}
        ran = str(mode.get("executed") or "none")
        executed[ran] = executed.get(ran, 0) + 1
        asked = str(mode.get("requested") or "auto")
        requested[asked] = requested.get(asked, 0) + 1
        if mode.get("fulfilled") is False:
            unfulfilled += 1
        for p in inference.get("providers", []):
            if p.get("provider_type") != "quantum":
                continue
            if p.get("contributed"):
                quantum_contributed += 1
                name = str(p.get("backend_id") or p.get("backend") or "unknown")
                backend_used[name] = backend_used.get(name, 0) + 1
            elif str(p.get("reason_code", "")).startswith("quantum_backend_"):
                backend_refused += 1
    return {
        "scope": "live_prompt_scans",
        "scans": len(history),
        "unrecorded": unrecorded,
        "executed_mode": executed,
        "requested_mode": requested,
        "mode_not_fulfilled": unfulfilled,
        "ml_status": ml_status,
        "quantum_contributed": quantum_contributed,
        "quantum_backend_used": backend_used,
        "quantum_backend_refused": backend_refused,
    }
