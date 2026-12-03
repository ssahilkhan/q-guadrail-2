"""Endpoint-level tests for ``POST /api/v1/training`` parameter bounds.

``tests/unit/test_product_schema_bounds.py`` checks the schema alone. These
tests go through the real HTTP stack (routing, auth, validation, response) and
replace only ``training_service.submit_run`` with a recorder, so no training
job is started. The recorder proves that rejected requests never reach the
service and that accepted requests pass exactly the validated values.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from q_guardian.api.services import training_service

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

URL = "/api/v1/training"
_SECRET = "hf_TEST_SECRET_LEAK_CHECK_12345"


class _FakeJob:
    id = "job-test"

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "state": "queued"}


@pytest.fixture
def submitted(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Record submit_run calls instead of starting a real training job."""
    calls: list[dict[str, Any]] = []

    def fake_submit_run(**kwargs: Any) -> _FakeJob:
        calls.append(kwargs)
        return _FakeJob()

    monkeypatch.setattr(training_service, "submit_run", fake_submit_run)
    return calls


EXCESSIVE = [
    {"quantum_cap": 1_001},
    {"quantum_cap": 10**9},
    {"quantum_shots": 100_001},
    {"quantum_shots": 1_000_000},
    {"n_estimators": 1_001},
    {"max_samples_per_class": 50_001},
    {"seed": 2**31},
    {"contamination": 0.51},
    {"contamination": 1.0},
    {"quantum_feature_count": 12},  # SWAP-test kernel needs 2n+1 > 24 qubits
    {"validation_ratio": 1.0},
    {"threshold": 1.01},
]

INVALID = [
    {"quantum_cap": 0},
    {"quantum_cap": -1},
    {"quantum_shots": 0},
    {"quantum_shots": -5},
    {"n_estimators": 0},
    {"max_samples_per_class": 0},
    {"seed": -1},
    {"contamination": 0.0},
    {"contamination": -0.1},
    {"quantum_feature_count": 0},
    {"validation_ratio": -0.1},
    {"threshold": -0.01},
    {"quantum_cap": "many"},
    {"quantum_shots": 1.5},
    {"seed": "forty-two"},
    {"quantum": "perhaps"},
    {"name": "../escape"},
    {"name": "a/b"},
    {"dataset_ids": "not-a-list"},
    {"dataset_ids": [f"d{i}" for i in range(21)]},
]


@pytest.mark.parametrize("params", EXCESSIVE, ids=lambda p: str(p))
async def test_excessive_values_rejected_with_422(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], params: dict[str, Any]
) -> None:
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 422
    assert submitted == []


@pytest.mark.parametrize("params", INVALID, ids=lambda p: str(p))
async def test_invalid_values_rejected_with_422(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], params: dict[str, Any]
) -> None:
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 422
    assert submitted == []


async def test_values_at_the_upper_bounds_are_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    params = {
        "quantum_cap": 1_000,
        "quantum_shots": 100_000,
        "n_estimators": 1_000,
        "max_samples_per_class": 50_000,
        "seed": 2**31 - 1,
        "contamination": 0.5,
        "quantum_feature_count": 11,  # largest n with 2n+1 <= 24 qubits
        "threshold": 1.0,
    }
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 200
    assert len(submitted) == 1
    for key, value in params.items():
        assert submitted[0][key] == value


async def test_values_at_the_lower_bounds_are_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    params = {
        "quantum_cap": 1,
        "quantum_shots": 1,
        "n_estimators": 1,
        "max_samples_per_class": 1,
        "seed": 0,
        "contamination": 0.01,
        "quantum_feature_count": 1,
        "threshold": 0.0,
        "validation_ratio": 0.0,
    }
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 200
    for key, value in params.items():
        assert submitted[0][key] == value


async def test_research_configuration_is_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    params = {
        "name": "qsvm-research.run_1",
        "quantum": True,
        "quantum_cap": 200,
        "quantum_shots": 128,
        "quantum_feature_count": 5,
        "n_estimators": 50,
        "contamination": 0.2,
        "seed": 42,
    }
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["id"] == "job-test"
    assert len(submitted) == 1
    for key, value in params.items():
        assert submitted[0][key] == value


async def test_empty_body_uses_service_defaults(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await authorized_client.post(URL, json={})
    assert response.status_code == 200
    assert len(submitted) == 1
    assert submitted[0]["dataset_ids"] is None
    assert submitted[0]["quantum_cap"] is None


async def test_unknown_sensitive_fields_are_ignored_and_never_echoed(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await authorized_client.post(
        URL,
        json={
            "seed": 7,
            "hf_token": _SECRET,
            "api_key": _SECRET,
            "password": _SECRET,
            "provider_weights": {"quantum": 1e9},
            "output_dir": "/etc",
        },
    )
    assert response.status_code == 200
    assert len(submitted) == 1
    call = submitted[0]
    assert call["seed"] == 7
    assert not {"hf_token", "api_key", "password", "provider_weights", "output_dir"} & set(call)
    assert _SECRET not in repr(call)
    assert _SECRET not in response.text


async def test_unknown_dataset_still_reaches_service_validation(
    authorized_client: AsyncClient,
) -> None:
    """Schema-valid but unknown dataset: the real service rejects it (400)."""
    response = await authorized_client.post(URL, json={"dataset_ids": ["not-a-real-dataset"]})
    assert response.status_code == 400


async def test_unauthenticated_request_is_refused(
    client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await client.post(URL, json={"seed": 1})
    assert response.status_code in (401, 403)
    assert submitted == []
