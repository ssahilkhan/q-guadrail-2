"""Pipeline base classes for Q-Guardian framework.

Defines the ``PipelineStep`` and ``DetectionPipeline`` interfaces
that concrete pipelines must implement. Steps (rule detection,
ML inference, fusion) implement ``PipelineStep`` and are composed
into a ``DetectionPipeline``.

Note: Concrete detector imports happen lazily inside pipeline method
bodies to avoid namespace collisions with ``q_guardian.__init__.py``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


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
        context: Dict[str, Any],
        **kwargs: Any,
    ) -> Dict[str, Any]:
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
    async def run(self, prompt: str, **kwargs: Any) -> Dict[str, Any]:
        """Run the full pipeline on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Pipeline-specific arguments (e.g., mode, thresholds).

        Returns:
            Dictionary with detection results including ``risk_score``,
            ``confidence``, ``findings``, ``ml_status``, etc.
        """


__all__ = [
    "PipelineStep",
    "DetectionPipeline",
]
