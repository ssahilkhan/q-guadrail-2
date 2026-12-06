"""Core interfaces for Q-Guardian framework.

Defines abstraction interfaces that concrete implementations must adhere to.
These are intentionally minimal and keep the framework core FastAPI-independent.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class DetectorBackend(ABC):
    """Abstract base class for detection backends.

    All concrete detectors (rule-based, classical ML, quantum ML)
    should implement this interface so they can be treated uniformly
    by the framework.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the detector backend name."""

    @property
    @abstractmethod
    def type(self) -> str:
        """Return the detector type: ``rule``, ``classical_ml``, or ``quantum``."""

    @abstractmethod
    async def detect(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """Run detection on a prompt and return results.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Additional arguments (e.g., threshold, mode).

        Returns:
            Dictionary with at least ``risk_score``, ``confidence``,
            and ``ml_status`` keys.
        """

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Return backend health status."""


class FusionStrategy(ABC):
    """Abstract base class for hybrid fusion strategies.

    The ``HybridFusionEngine`` delegates to an active strategy
    to combine provider predictions into a fused result.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the strategy name."""

    @abstractmethod
    async def fuse(
        self,
        predictions: List[dict[str, Any]],
        weights: Dict[str, float],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Fuse multiple provider predictions.

        Args:
            predictions: List of per-provider prediction dicts.
            weights: Dict of provider weights.
            **kwargs: Additional fusion arguments.

        Returns:
            Dictionary with at least ``fusion`` (fused risk score),
            ``confidence`` (ensemble agreement), and ``metadata`` keys.
        """


class ModelProfile(ABC):
    """Abstract base class for model profile information.

    Provides metadata about a loaded model artifact without
    exposing implementation details.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the model name."""

    @property
    @abstractmethod
    def version(self) -> str:
        """Return the model version."""

    @property
    @abstractmethod
    def provider_ids(self) -> List[str]:
        """Return registered provider IDs in this model."""

    @property
    @abstractmethod
    def quantum_status(self) -> dict[str, str]:
        """Return quantum provider status: ``active``, ``absent``, or ``inactive``."""

    @property
    @abstractmethod
    def artifact_path(self) -> str:
        """Return the path to the model artifact."""

    @abstractmethod
    def is_loaded(self) -> bool:
        """Return True when the model is loaded in memory."""


class PipelineStep(ABC):
    """Abstract base class for a pipeline step in a ``DetectionPipeline``.

    Each step (normalization, rule extraction, ML inference, fusion)
    implements this interface so the pipeline can be configured
    and executed dynamically.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the step name."""

    @abstractmethod
    async def execute(
        self,
        prompt: str,
        context: dict[str, Any],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Execute the pipeline step.

        Args:
            prompt: The prompt text.
            context: Shared context dict passed between steps.
            **kwargs: Step-specific arguments.

        Returns:
            Dictionary with step output to be merged into context.
    """


class DetectionPipeline(ABC):
    """Abstract base class for a detection pipeline.

    A pipeline composes multiple ``PipelineStep`` instances
    into a sequential (or conditional) execution order.
    The pipeline is responsible for:
    - Managing step execution order
    - Passing context between steps
    - Collecting and merging results
    - Producing a final ``DetectionResult``
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the pipeline name."""

    @abstractmethod
    async def run(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """Run the full pipeline on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Pipeline-specific arguments (e.g., mode, thresholds).

        Returns:
            Dictionary with detection results including ``risk_score``,
            ``confidence``, ``findings``, ``ml_status``, etc.
        """


__all__ = [
    "DetectorBackend",
    "FusionStrategy",
    "ModelProfile",
    "PipelineStep",
    "DetectionPipeline",
]
