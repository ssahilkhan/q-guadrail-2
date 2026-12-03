"""Endpoint-level tests for ``POST /api/v1/scans`` parameter validation.

The schema (``StartScanRequest``) bounds ``k`` (2-10), ``seed`` (0..2**31-1),
``threshold`` (0..1), ``target`` length (1-200) and restricts ``type`` to
``cv``/``model_eval``. It does NOT restrict the characters of ``target``:
traversal-style targets pass the schema and are refused by the service
(``artifacts.child`` -> 400, no job). So the tests are split:

* schema-level rejections use a recorder in place of ``scan_service.submit_scan``
  and assert the service is never reached;
* traversal targets run against the real service and assert a 400 and that no
  job was submitted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from q_guardian.api.services import job_runner, scan_service

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

URL = "/api/v1/scans"
_SECRET = "hf_TEST_SECRET_LEAK_CHECK_12345"


class _FakeJob:
    id = "scan-test"

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "state": "queued"}


@pytest.fixture
def submitted(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake_submit_scan(**kwargs: Any) -> _FakeJob:
        calls.append(kwargs)
        return _FakeJob()

    monkeypatch.setattr(scan_service, "submit_scan", fake_submit_scan)
    return calls


def _body(**overrides: Any) -> dict[str, Any]:
    return {"target": "some-dataset", **overrides}


REJECTED = [
    {"k": 1},
    {"k": 0},
    {"k": -3},
    {"k": 11},
    {"k": 10**6},
    {"k": "three"},
    {"k": 2.5},
    {"seed": -1},
    {"seed": 2**31},
    {"seed": 10**12},
    {"seed": "forty-two"},
    {"seed": 1.5},
    {"threshold": -0.01},
    {"threshold": 1.01},
    {"threshold": 5},
    {"threshold": "high"},
    {"type": "other"},
    {"type": ""},
    {"ablate": "perhaps"},
    {"target": ""},
    {"target": "a" * 201},
    {"target": "a" * 10_000},
    {"target": None},
    {"target": ["x"]},
    {"target": 123},
]


@pytest.mark.parametrize("params", REJECTED, ids=lambda p: str(p)[:60])
async def test_invalid_or_excessive_values_rejected_with_422(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], params: dict[str, Any]
) -> None:
    response = await authorized_client.post(URL, json=_body(**params))
    assert response.status_code == 422
    assert submitted == []


async def test_missing_target_rejected_with_422(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    for payload in ({}, {"k": 3}, {"seed": 1}):
        response = await authorized_client.post(URL, json=payload)
        assert response.status_code == 422
    assert submitted == []


@pytest.mark.parametrize("k", [2, 3, 10])
async def test_k_boundaries_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], k: int
) -> None:
    response = await authorized_client.post(URL, json=_body(k=k))
    assert response.status_code == 200
    assert submitted[-1]["k"] == k


@pytest.mark.parametrize("seed", [0, 1, 2**31 - 1])
async def test_seed_boundaries_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], seed: int
) -> None:
    response = await authorized_client.post(URL, json=_body(seed=seed))
    assert response.status_code == 200
    assert submitted[-1]["seed"] == seed


@pytest.mark.parametrize("threshold", [0, 0.0, 0.5, 1, 1.0])
async def test_threshold_boundaries_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], threshold: float
) -> None:
    response = await authorized_client.post(URL, json=_body(threshold=threshold))
    assert response.status_code == 200
    assert submitted[-1]["threshold"] == threshold


@pytest.mark.parametrize("length", [1, 200])
async def test_target_length_boundaries_accepted(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]], length: int
) -> None:
    target = "a" * length
    response = await authorized_client.post(URL, json={"target": target})
    assert response.status_code == 200
    assert submitted[-1]["target"] == target


async def test_all_upper_boundaries_together_reach_the_recorder(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    params = {
        "type": "model_eval",
        "target": "a" * 200,
        "k": 10,
        "seed": 2**31 - 1,
        "threshold": 1.0,
        "ablate": True,
    }
    response = await authorized_client.post(URL, json=params)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["id"] == "scan-test"
    assert len(submitted) == 1
    expected = {k: v for k, v in params.items() if k != "type"} | {"kind": "model_eval"}
    assert submitted[0] == expected


async def test_defaults_are_applied(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await authorized_client.post(URL, json=_body())
    assert response.status_code == 200
    call = submitted[0]
    assert (call["kind"], call["k"], call["seed"], call["threshold"], call["ablate"]) == (
        "cv",
        3,
        42,
        0.5,
        False,
    )


async def test_unknown_sensitive_fields_are_ignored_and_never_echoed(
    authorized_client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await authorized_client.post(
        URL,
        json=_body(
            seed=7,
            hf_token=_SECRET,
            api_key=_SECRET,
            password=_SECRET,
            output_dir="/etc",
            model_path="/etc/passwd",
        ),
    )
    assert response.status_code == 200
    call = submitted[0]
    assert call["seed"] == 7
    assert not {"hf_token", "api_key", "password", "output_dir", "model_path"} & set(call)
    assert _SECRET not in repr(call)
    assert _SECRET not in response.text


TRAVERSAL_TARGETS = [
    "..",
    "../..",
    "../../etc/passwd",
    r"..\..\windows\system32",
    "/etc/passwd",
    r"C:\Windows\System32",
    "a/../../b",
    "....//....//x",
    "%2e%2e%2f",
    "x\x00y",
]


@pytest.mark.parametrize("target", TRAVERSAL_TARGETS, ids=lambda t: repr(t)[:40])
async def test_traversal_targets_are_refused_by_the_real_service(
    authorized_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """These pass the schema; the service must refuse them (400) and start no job."""
    started: list[Any] = []

    class _Runner:
        def submit(self, **kwargs: Any) -> None:
            started.append(kwargs)

    monkeypatch.setattr(job_runner, "get_job_runner", lambda: _Runner())
    response = await authorized_client.post(URL, json={"target": target})
    assert response.status_code == 400
    assert started == []


async def test_unauthenticated_request_is_refused(
    client: AsyncClient, submitted: list[dict[str, Any]]
) -> None:
    response = await client.post(URL, json=_body())
    assert response.status_code in (401, 403)
    assert submitted == []
