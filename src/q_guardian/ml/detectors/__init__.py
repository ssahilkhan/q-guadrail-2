"""Runtime ML detectors plugging into the threat-analysis pipeline."""

from __future__ import annotations

from q_guardian.ml.detectors.hybrid_evaluator import HybridEvaluatorPromptDetector

__all__ = ["HybridEvaluatorPromptDetector"]
