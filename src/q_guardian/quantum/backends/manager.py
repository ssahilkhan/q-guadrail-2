"""BackendManager — manages quantum backend lifecycle and selection."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import structlog

from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.quantum.exceptions import BackendNotAvailableError

if TYPE_CHECKING:
    from q_guardian.quantum.backends.base import QuantumBackend
    from q_guardian.secret_management.manager import SecretManager

logger = structlog.get_logger("quantum.backend_manager")

_HARDWARE_TYPES = frozenset({QuantumBackendType.QISKIT_RUNTIME, QuantumBackendType.IBM_QUANTUM})

# Fallback chain: qiskit-runtime -> qiskit-aer -> local-simulator
_DEFAULT_FALLBACK_CHAIN = [
    "qiskit-runtime",
    "qiskit-aer",
    "local-simulator",
]


class BackendManager:
    """Manages registration, selection, and health of quantum backends.

    Provides backend discovery, lazy initialization, health monitoring,
    and fallback strategies when preferred backends are unavailable.
    """

    def __init__(
        self, config: QuantumBackendConfig | None = None, secrets: SecretManager | None = None
    ) -> None:
        self._config = config or QuantumBackendConfig()
        self._secrets = secrets
        self._backends: dict[str, QuantumBackend] = {}
        self._active_backend: QuantumBackend | None = None
        self._fallback_order: list[str] = list(_DEFAULT_FALLBACK_CHAIN)

    @property
    def active_backend(self) -> QuantumBackend | None:
        """Return the currently active backend."""
        return self._active_backend

    @property
    def backend_count(self) -> int:
        """Return the number of registered backends."""
        return len(self._backends)

    @property
    def config(self) -> QuantumBackendConfig:
        """Return the backend configuration."""
        return self._config

    def register_backend(self, backend: QuantumBackend) -> None:
        """Register a quantum backend.

        Args:
            backend: The backend to register.
        """
        self._backends[backend.name] = backend
        logger.info("backend_registered", backend=backend.name)

    def unregister_backend(self, name: str) -> bool:
        """Unregister a backend by name.

        Args:
            name: Backend name.

        Returns:
            True if the backend was found and removed.
        """
        if name in self._backends:
            del self._backends[name]
            if self._active_backend and self._active_backend.name == name:
                self._active_backend = None
            logger.info("backend_unregistered", backend=name)
            return True
        return False

    def get_backend(self, name: str) -> QuantumBackend | None:
        """Get a backend by name.

        Args:
            name: Backend name.

        Returns:
            The backend instance, or None if not found.
        """
        return self._backends.get(name)

    def list_backends(self) -> list[str]:
        """List all registered backend names.

        Returns:
            List of backend names.
        """
        return list(self._backends.keys())

    def set_active_backend(self, name: str) -> None:
        """Set the active backend by name.

        Args:
            name: Backend name to activate.

        Raises:
            BackendNotAvailableError: If the backend is not registered.
        """
        backend = self._backends.get(name)
        if backend is None:
            msg = f"Backend '{name}' is not registered"
            raise BackendNotAvailableError(msg)
        self._active_backend = backend
        logger.info("active_backend_set", backend=name)

    @property
    def hardware_requested(self) -> bool:
        """True if the configuration or the active backend asks for real hardware."""
        if self._config.backend_type in _HARDWARE_TYPES:
            return True
        active = self._active_backend
        return active is not None and active.backend_info.supports_hardware

    def _is_usable(self, backend: QuantumBackend, hardware: bool) -> bool:
        return backend.is_available() and (not hardware or backend.backend_info.supports_hardware)

    def has_usable_backend(self) -> bool:
        """True if some registered backend can serve what was requested."""
        hardware = self.hardware_requested
        return any(self._is_usable(b, hardware) for b in self._backends.values())

    def get_active_or_fallback(self, require_hardware: bool = False, allow_simulator_fallback: bool = True) -> QuantumBackend:
        """Get the active backend, or find an available fallback.

        Args:
            require_hardware: Force the hardware requirement for this call.
            allow_simulator_fallback: If True (default), allows falling back from hardware
                to simulator backends when hardware is unavailable. If False, only
                hardware backends are considered when hardware is requested.

        Returns:
            An available quantum backend.

        Raises:
            BackendNotAvailableError: If no suitable backend is available.
        """
        hardware = require_hardware or self.hardware_requested
        active = self._active_backend
        if active and self._is_usable(active, hardware):
            return active

        for name in [*self._fallback_order, *self._backends]:
            backend = self._backends.get(name)
            if backend and self._is_usable(backend, hardware):
                self._active_backend = backend
                logger.warning(
                    "fallback_backend_selected",
                    backend=name,
                    replaced=active.name if active else None,
                )
                return backend

        # If hardware was requested but no hardware backend available, try simulator fallback
        if hardware and allow_simulator_fallback:
            for name in [*self._fallback_order, *self._backends]:
                backend = self._backends.get(name)
                if backend and backend.is_available() and not backend.backend_info.supports_hardware:
                    self._active_backend = backend
                    logger.warning(
                        "hardware_unavailable_fell_back_to_simulator",
                        backend=name,
                        original_hardware_requested=True,
                    )
                    return backend

        msg = (
            "No quantum hardware backend is available; simulators are not substituted for hardware"
            if hardware and not allow_simulator_fallback
            else "No quantum backends are available"
        )
        raise BackendNotAvailableError(msg)

    def set_fallback_order(self, names: list[str]) -> None:
        """Set the fallback order for backend selection.

        Args:
            names: Ordered list of backend names to try as fallback.
        """
        self._fallback_order = list(names)

    def health_check(self) -> dict[str, dict[str, object]]:
        """Check health of all registered backends.

        Returns:
            Dictionary mapping backend names to health status.
        """
        results: dict[str, dict[str, object]] = {}
        for name, backend in self._backends.items():
            results[name] = backend.health()
        return results

    def get_available_backends(self) -> list[str]:
        """Get names of all currently available backends.

        Returns:
            List of available backend names.
        """
        return [name for name, backend in self._backends.items() if backend.is_available()]

    def create_default_backend(self) -> QuantumBackend:
        """Create and register the backend named by ``config.backend_type``.

        A Qiskit backend is registered even when its SDK or provider is
        unavailable, so health reports it; nothing is substituted for it.

        Returns:
            The newly created backend.

        Raises:
            BackendNotAvailableError: If no adapter exists for the type.
        """
        backend_type = self._config.backend_type
        backend: QuantumBackend
        if backend_type in (QuantumBackendType.SIMULATOR, QuantumBackendType.LOCAL):
            from q_guardian.quantum.backends.simulator import (
                LocalSimulatorBackend,
                NoiseConfig,
                NoiseModel,
            )

            noise_config = NoiseConfig(
                model=NoiseModel(self._config.noise_model),
                depolarizing_prob=self._config.noise_depolarizing_prob,
                bit_flip_prob=self._config.noise_bit_flip_prob,
                phase_flip_prob=self._config.noise_phase_flip_prob,
                amplitude_damping_prob=self._config.noise_amplitude_damping_prob,
            )

            backend = LocalSimulatorBackend(
                num_qubits=self._config.num_qubits,
                seed=self._config.seed,
                noise_config=noise_config,
            )
        elif backend_type is QuantumBackendType.QISKIT_AER:
            from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend

            backend = QiskitAerBackend(self._config)
        elif backend_type is QuantumBackendType.PENNYLANE:
            from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend

            backend = PennyLaneBackend(self._config)
        elif backend_type in _HARDWARE_TYPES:
            from q_guardian.quantum.backends.qiskit_backend import QiskitRuntimeBackend

            backend = QiskitRuntimeBackend(self._config, self._secrets)
        else:
            msg = f"No backend adapter is implemented for backend_type '{backend_type.value}'"
            raise BackendNotAvailableError(msg)

        self.register_backend(backend)
        if self._active_backend is None:
            self._active_backend = backend
        return backend


# -- Process-wide manager --------------------------------------------------------------
#
# One manager per process keeps backend instances and their provider clients from
# multiplying per request. Building it is lazy and backend-free: importing the
# package or starting the app never constructs a backend or contacts a provider.
_backend_manager: BackendManager | None = None
_backend_manager_lock = threading.Lock()


def get_backend_manager(
    config: QuantumBackendConfig | None = None,
    secrets: SecretManager | None = None,
) -> BackendManager:
    """Return the process-wide :class:`BackendManager`, creating it on first use.

    Args:
        config: Used only when the manager is first created.
        secrets: Used only when the manager is first created.

    Returns:
        The shared backend manager. No backend is registered or authenticated
        by calling this function.
    """
    global _backend_manager
    if _backend_manager is None:
        with _backend_manager_lock:
            if _backend_manager is None:
                _backend_manager = BackendManager(config=config, secrets=secrets)
    return _backend_manager


def reset_backend_manager() -> None:
    """Forget the cached manager (tests and explicit reconfiguration)."""
    global _backend_manager
    with _backend_manager_lock:
        _backend_manager = None
