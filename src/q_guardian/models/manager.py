"""Model lifecycle management for Q-Guardian framework.

Provides model registration, lifecycle tracking, and loading abstractions
for classical ML and quantum model artifacts. Wraps the existing
``q_guardian.ml.models.model_manager.ModelManager`` with framework‑compatible
interfaces.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from q_guardian.core.interfaces import ModelProfile
from q_guardian.core.exceptions import QGuardianError
from q_guardian.ml.models.model_manager import ModelManager as _OriginalModelManager
from q_guardian.ml.base import ModelRegistry

logger = logging.getLogger("q_guardian.models.manager")


class ModelManager:
    """Framework‑compatible model manager.

    Wraps ``q_guardian.ml.models.model_manager.ModelManager`` to provide
    a stable interface for model registration, lifecycle tracking, and
    loading. Designed so that Module 6 (Quantum) can register new models
    without modifying this layer.
    """

    def __init__(self, registry: Optional[_OriginalModelManager] = None) -> None:
        self._manager: _OriginalModelManager = registry or _OriginalModelManager()
        self._name = "model-manager"

    # ── Model registration ─────────────────────────────────────────────

    def register_model(self, model: Any) -> None:
        """Register a model instance with the manager.

        Args:
            model: The model instance to register. Must have a ``name``
                attribute or the manager will assign one.
        """
        try:
            self._manager.register_model(model)
            logger.info("model_registered", model=getattr(model, "name", "unknown"))
        except Exception as exc:
            logger.error("model_registration_failed", error=str(exc))
            raise

    def unregister_model(self, name: str) -> bool:
        """Unregister a model by name.

        Args:
            name: The model name to remove.

        Returns:
            True if the model was unregistered, False if not found.
        """
        try:
            result = self._manager.unregister_model(name)
            logger.info("model_unregistered", model_name=name)
            return result
        except Exception as exc:
            logger.error("model_unregistration_failed", error=str(exc))
            return False

    def get_model(self, name: str) -> Any:
        """Get a registered model by name.

        Args:
            name: The model name.

        Returns:
            The model instance, or None if not found.
        """
        try:
            return self._manager.get_model(name)
        except Exception as exc:
            logger.error("model_get_failed", error=str(exc))
            return None

    def list_models(self) -> List[Dict[str, Any]]:
        """List all registered models with their metadata.

        Returns:
            List of dicts with model metadata (name, version, status, etc.).
        """
        try:
            models = self._manager.list_models()
            result: List[Dict[str, Any]] = []
            for meta in models:
                result.append(
                    {
                        "name": getattr(meta, "name", "unknown"),
                        "model_type": getattr(meta, "model_type", "unknown").value
                        if hasattr(meta, "model_type")
                        else "unknown",
                        "backend": getattr(meta, "backend", "unknown").value
                        if hasattr(meta, "backend")
                        else "unknown",
                        "version": getattr(meta, "version", "unknown"),
                        "status": getattr(meta, "status", "unknown").value
                        if hasattr(meta, "status")
                        else "unknown",
                        "description": getattr(meta, "description", ""),
                    }
                )
            return result
        except Exception as exc:
            logger.error("model_list_failed", error=str(exc))
            return []

    def health(self) -> Dict[str, Any]:
        """Return manager health status.

        Returns:
            Dictionary with total_models and loaded_models counts.
        """
        try:
            return self._manager.health()
        except Exception as exc:
            logger.error("model_health_failed", error=str(exc))
            return {"total_models": 0, "loaded_models": 0, "models": {}}

    def load_model(self, model_path: str, **kwargs: Any) -> Any:
        """Load a model from the specified path.

        Args:
            model_path: Path to the model artifact file or directory.
            **kwargs: Additional loading arguments (e.g., integrity checking).

        Returns:
            The loaded model instance.
        """
        try:
            return self._manager.load_model(model_path, **kwargs)
        except Exception as exc:
            logger.error("model_load_failed", error=str(exc), path=model_path)
            raise

    def register_detector(self, detector: Any) -> None:
        """Register a detector/classifier with the inference engine.

        Args:
            detector: The detector instance to register.
        """
        try:
            self._manager.register_detector(detector)
            logger.info("detector_registered", detector=getattr(detector, "name", "unknown"))
        except Exception as exc:
            logger.error("detector_registration_failed", error=str(exc))
            raise

    # ── Property accessors ─────────────────────────────────────────────

    @property
    def registry(self) -> ModelRegistry:
        """Return the underlying model registry."""
        return self._manager.registry

    @property
    def name(self) -> str:
        """Return the manager name."""
        return self._name


class ModelLoadingError(QGuardianError):
    """Raised when a model artifact cannot be loaded."""

    def __init__(
        self,
        message: str,
        artifact_path: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        if artifact_path:
            actual_details = dict(details or {}, artifact_path=artifact_path)
        else:
            actual_details = details
        super().__init__(
            message=message,
            code=code or "MODEL_LOAD_FAILED",
            details=actual_details,
        )


__all__ = [
    "ModelManager",
    "ModelLoadingError",
]
