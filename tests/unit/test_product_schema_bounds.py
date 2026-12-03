"""Regression tests: training/scan job parameters have upper bounds."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from q_guardian.schemas.product import StartScanRequest, StartTrainingRequest

TOO_BIG = [
    {"quantum_cap": 1_001},
    {"quantum_cap": 10**9},
    {"quantum_shots": 100_001},
    {"quantum_shots": 1_000_000},
    {"n_estimators": 1_001},
    {"max_samples_per_class": 50_001},
    {"seed": 2**31},
    {"contamination": 0.0},
    {"contamination": 0.51},
]


@pytest.mark.parametrize("params", TOO_BIG)
def test_training_rejects_out_of_range(params: dict) -> None:
    with pytest.raises(ValidationError):
        StartTrainingRequest(**params)


def test_training_accepts_values_used_in_research() -> None:
    request = StartTrainingRequest(
        quantum=True,
        quantum_cap=200,
        quantum_shots=128,
        quantum_feature_count=5,
        n_estimators=50,
        contamination=0.2,
        seed=42,
    )
    assert request.quantum_cap == 200


def test_scan_seed_is_bounded() -> None:
    with pytest.raises(ValidationError):
        StartScanRequest(target="x", seed=2**31)
    assert StartScanRequest(target="x", seed=2**31 - 1).seed == 2**31 - 1


def test_training_request_cannot_carry_secrets_or_weights() -> None:
    request = StartTrainingRequest(hf_token="secret", provider_weights={"x": 1e9})  # type: ignore[call-arg]
    assert not hasattr(request, "hf_token")
    assert not hasattr(request, "provider_weights")
