"""Fusion module for Q-Guardian framework.

Provides the hybrid fusion engine that combines predictions from
multiple providers (rule-based, classical ML, quantum ML) using
configured fusion strategies.
"""

from __future__ import annotations

from q_guardian.fusion.engine import HybridFusionEngineAdapter

__all__ = [
    "HybridFusionEngineAdapter",
]
