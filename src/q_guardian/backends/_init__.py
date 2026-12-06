"""Backends module for Q-Guardian framework.

Provides classical and quantum execution backends for prompt scoring.

The ``ClassicalBackend`` runs sklearn/xgboost models for classical ML inference.
The ``QuantumBackend`` runs QSVM models with optional PennyLane/Qiskit backends.

Quantum backends are optional: when the required SDKs are not installed,
the detector degrades gracefully.
"""

from __future__ import annotations

from q_guardian.backends.classical import ClassicalBackend
from q_guardian.backends.quantum import QuantumBackend

__all__ = [
    "ClassicalBackend",
    "QuantumBackend",
]
