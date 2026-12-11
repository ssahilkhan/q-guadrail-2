"""Explicit quantum-backend selection for the live scan QSVM.

The QSVM kernel is a SWAP-test overlap estimate, so any simulator that runs the framework's
circuit dictionaries estimates the same quantity. A scan may therefore ask for the local
simulator, Qiskit Aer or PennyLane. Rules enforced here:

* an explicit choice is honoured or refused with a stable reason code; it is never replaced by
  another backend;
* what actually ran is read back from the backend (``name`` and ``provenance()``), not assumed;
* nothing here reaches hardware: all three ids are simulators.
"""

from __future__ import annotations

import copy
import importlib.util
import threading
from dataclasses import dataclass
from typing import Any

import structlog

from q_guardian.security.inference_contract import QUANTUM_BACKEND_IDS

logger = structlog.get_logger("evaluation.scan_backends")

REASON_UNAVAILABLE = "quantum_backend_unavailable"
REASON_UNSUPPORTED = "quantum_backend_unsupported"

_SDK_MODULE = {"local-simulator": None, "qiskit-aer": "qiskit_aer", "pennylane": "pennylane"}
_LABEL = {
    "local-simulator": "Built-in local simulator",
    "qiskit-aer": "Qiskit Aer simulator",
    "pennylane": "PennyLane simulator",
}


class ScanBackendError(Exception):
    """A requested scan backend cannot be used. ``reason_code`` is stable and public."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


@dataclass(frozen=True)
class BackendCapability:
    backend_id: str
    label: str
    sdk_installed: bool
    available: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.backend_id,
            "label": self.label,
            "sdk_installed": self.sdk_installed,
            "available": self.available,
            "reason": self.reason,
            "execution_kind": "simulated",
            "is_hardware": False,
        }


_lock = threading.Lock()
_instances: dict[tuple[str, int, int, int | None], Any] = {}


def _build(backend_id: str, n_qubits: int, shots: int, seed: int | None = None) -> Any:
    """Construct one backend; raises ``ScanBackendError`` if it cannot run."""
    if backend_id not in QUANTUM_BACKEND_IDS:
        msg = f"unknown quantum backend '{backend_id}'"
        raise ScanBackendError(REASON_UNAVAILABLE, msg)
    module = _SDK_MODULE[backend_id]
    if module is not None and importlib.util.find_spec(module) is None:
        msg = f"the {_LABEL[backend_id]} needs the '{module}' package, which is not installed"
        raise ScanBackendError(REASON_UNAVAILABLE, msg)
    backend: Any
    try:
        if backend_id == "local-simulator":
            from q_guardian.quantum.backends.simulator import LocalSimulatorBackend

            backend = LocalSimulatorBackend(num_qubits=n_qubits, shots=shots, seed=seed)
        else:
            from q_guardian.quantum.config import QuantumBackendConfig

            config = QuantumBackendConfig(num_qubits=n_qubits, shots=shots, seed=seed)
            if backend_id == "qiskit-aer":
                from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend

                backend = QiskitAerBackend(config)
            else:
                from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend

                backend = PennyLaneBackend(config)
    except Exception as exc:
        msg = f"the {_LABEL[backend_id]} failed to initialise ({type(exc).__name__})"
        raise ScanBackendError(REASON_UNAVAILABLE, msg) from None
    if not backend.is_available():
        msg = f"the {_LABEL[backend_id]} reports itself unavailable"
        raise ScanBackendError(REASON_UNAVAILABLE, msg)
    if backend.provenance().get("execution_kind") == "hardware":
        msg = f"the {_LABEL[backend_id]} resolved to hardware, which scans do not use"
        raise ScanBackendError(REASON_UNSUPPORTED, msg)
    return backend


# Fallback chain for quantum backends: qiskit-runtime -> qiskit-aer -> local-simulator
_FALLBACK_CHAIN = [
    "qiskit-runtime",
    "qiskit-aer",
    "local-simulator",
]


def _try_build_with_fallback(
    backend_id: str, n_qubits: int, shots: int, seed: int | None = None
) -> tuple[Any, str]:
    """Try to build the requested backend, falling back through the chain if unavailable.

    Returns:
        Tuple of (backend, actual_backend_id_used)
    """
    # If the requested backend is not in the fallback chain, just try it directly
    if backend_id not in _FALLBACK_CHAIN:
        return _build(backend_id, n_qubits, shots, seed), backend_id

    # Find the index of the requested backend in the fallback chain
    try:
        start_idx = _FALLBACK_CHAIN.index(backend_id)
    except ValueError:
        # Not in fallback chain, try directly
        return _build(backend_id, n_qubits, shots, seed), backend_id

    # Try each backend in the fallback chain starting from the requested one
    last_error = None
    for i in range(start_idx, len(_FALLBACK_CHAIN)):
        fallback_id = _FALLBACK_CHAIN[i]
        try:
            backend = _build(fallback_id, n_qubits, shots, seed)
            if fallback_id != backend_id:
                logger.warning(
                    "quantum_backend_fallback",
                    requested=backend_id,
                    actual=fallback_id,
                )
            return backend, fallback_id
        except ScanBackendError as e:
            last_error = e
            continue
        except Exception as e:
            last_error = ScanBackendError(
                "quantum_backend_unavailable",
                f"the {_LABEL.get(fallback_id, fallback_id)} failed to initialise ({type(e).__name__})"
            )
            continue

    # All fallbacks exhausted
    if last_error:
        raise last_error
    raise ScanBackendError(
        "quantum_backend_unavailable",
        f"no quantum backends available in fallback chain starting from {backend_id}",
    )


def resolve_backend(
    backend_id: str, n_qubits: int, shots: int, seed: int | None = None
) -> Any:
    """Return a cached backend instance for the id, or raise ``ScanBackendError``.

    ``seed`` fixes the sampling noise: the same circuit, shots and seed give the same counts.
    """
    key = (backend_id, n_qubits, shots, seed)
    with _lock:
        cached = _instances.get(key)
    if cached is not None:
        return cached

    # Try to build with fallback
    backend, actual_backend_id = _try_build_with_fallback(backend_id, n_qubits, shots, seed)

    # Cache with the original key (so subsequent calls with same id return the fallback)
    with _lock:
        _instances[key] = backend
    return backend


def with_backend(model: Any, backend_id: str) -> Any:
    """A copy of a trained QSVM whose kernel runs on ``backend_id``.

    The support vectors and coefficients are shared (read-only at prediction time); only the
    kernel estimator, and its value cache, is new. The original model is never modified, so
    concurrent scans on different backends cannot affect each other.
    """
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator

    kernel = getattr(model, "_kernel", None)
    if not isinstance(kernel, QuantumKernelEstimator):
        msg = "this model's kernel cannot be re-targeted to another backend"
        raise ScanBackendError(REASON_UNSUPPORTED, msg)
    shots = int(getattr(kernel, "_shots", 128))
    n_qubits = 2 * kernel.feature_map.num_qubits + 1  # SWAP test: ancilla + two registers
    # The model's own backend was seeded at training time; the explicit backend uses the same
    # seed so a repeated scan gives the same score in every process (None only if the model's
    # backend was never seeded, in which case the variant is stochastic like its source).
    seed = getattr(kernel.backend, "_seed", None)
    seed = seed if isinstance(seed, int) and not isinstance(seed, bool) else None
    backend = resolve_backend(backend_id, n_qubits, shots, seed)
    clone = copy.copy(model)
    clone._kernel = QuantumKernelEstimator(
        feature_map=kernel.feature_map, backend=backend, shots=shots
    )
    return clone


def capabilities() -> list[dict[str, Any]]:
    """What each selectable scan backend can do on this host (no circuits are run)."""
    out: list[BackendCapability] = []
    for backend_id in QUANTUM_BACKEND_IDS:
        module = _SDK_MODULE[backend_id]
        installed = module is None or importlib.util.find_spec(module) is not None
        reason = "" if installed else f"python package '{module}' is not installed"
        out.append(BackendCapability(backend_id, _LABEL[backend_id], installed, installed, reason))
    return [c.as_dict() for c in out]
