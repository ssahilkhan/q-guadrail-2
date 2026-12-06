"""Explicit quantum-backend selection on the live scan path (real pipeline, real backends).

A QSVM trained on the local simulator is scored on the backend the caller names. The rules under
test: the backend that ran is the one reported (read from the backend, never assumed); an explicit
backend that cannot run is reported unavailable and is never replaced by another; the selection is
request-scoped; nothing is ever labelled hardware. Aer and PennyLane tests run only where those
packages are installed (the 3.13 quantum environment) and are skipped, not faked, elsewhere.
"""

from __future__ import annotations

import asyncio
import importlib.util
from typing import TYPE_CHECKING, Any

import pytest

from q_guardian.evaluation import scan_backends
from q_guardian.security.inference_contract import (
    InferenceMode,
    requested_inference_mode,
    requested_quantum_backend,
)
from tests.integration.test_unified_inference_modes import (
    BENIGN,
    INJECTION,
    SCAN,
    _assert_valid_numbers,
    _plugin,
    _provider,
    _train,
    _wire,
)

if TYPE_CHECKING:
    from pathlib import Path

    from httpx import AsyncClient

HAS_AER = importlib.util.find_spec("qiskit_aer") is not None
HAS_PENNYLANE = importlib.util.find_spec("pennylane") is not None


@pytest.fixture(scope="module")
def quantum_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _train(quantum=True).save_state(tmp_path_factory.mktemp("quantum_backend"))


async def _scan(plugin: Any, prompt: str, mode: str, backend: str | None) -> dict[str, Any]:
    t1 = requested_inference_mode.set(InferenceMode(mode))
    t2 = requested_quantum_backend.set(backend)
    try:
        return await plugin.scan_prompt(prompt)
    finally:
        requested_quantum_backend.reset(t2)
        requested_inference_mode.reset(t1)


@pytest.fixture
def no_sdk_backends(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make Aer and PennyLane unimportable, whatever this interpreter has installed."""
    real = importlib.util.find_spec

    def fake(name: str, *args: Any, **kwargs: Any) -> Any:
        if name in ("qiskit_aer", "pennylane"):
            return None
        return real(name, *args, **kwargs)

    monkeypatch.setattr(scan_backends.importlib.util, "find_spec", fake)
    monkeypatch.setattr(scan_backends, "_instances", {})


class TestExplicitBackendIsNeverSubstituted:
    @pytest.mark.parametrize("backend", ["qiskit-aer", "pennylane"])
    @pytest.mark.asyncio
    async def test_qml_with_an_unavailable_backend_is_unavailable(
        self, quantum_dir: Path, no_sdk_backends: None, backend: str
    ) -> None:
        report = (await _scan(_plugin(quantum_dir), INJECTION, "qml", backend))["inference"]
        qsvm = _provider(report, "qsvm")
        assert report["mode"]["requested_backend"] == backend
        assert report["mode"]["executed"] is None  # nothing ran: no classical stand-in
        assert qsvm["state"] == "failed" and qsvm["score"] is None
        assert qsvm["executed"] is False
        assert qsvm["backend_id"] == ""  # not the local simulator, not anything
        assert qsvm["reason_code"] == "quantum_backend_unavailable"
        assert "quantum_backend_unavailable" in report["mode"]["reason_codes"]
        assert report["risk"]["model_score"] is None and report["confidence"]["value"] is None
        # P0: no valid inference is never ALLOW. The rule engine alone now matches INJECTION, so the
        # decision is "block" (it was "review" before the rule-engine hardening); either is
        # acceptable here.
        assert report["decision"] in {"review", "block"}
        assert report["detection"]["ml_status"] == "unavailable"
        _assert_valid_numbers(report)

    @pytest.mark.asyncio
    async def test_hyd_with_an_unavailable_backend_degrades_to_ml_and_says_so(
        self, quantum_dir: Path, no_sdk_backends: None
    ) -> None:
        report = (await _scan(_plugin(quantum_dir), BENIGN, "hyd", "qiskit-aer"))["inference"]
        assert report["mode"]["executed"] == "ml" and report["mode"]["fulfilled"] is False
        assert _provider(report, "qsvm")["reason_code"] == "quantum_backend_unavailable"
        assert "quantum_backend_unavailable" in report["mode"]["reason_codes"]
        assert report["detection"]["degraded"] is True
        assert "quantum_backend_unavailable" in report["detection"]["reason_codes"]
        # An optional provider failing on benign input does not turn a benign prompt away.
        assert report["decision"] == "allow"

    @pytest.mark.asyncio
    async def test_an_unavailable_backend_does_not_poison_later_scans(
        self, quantum_dir: Path, no_sdk_backends: None
    ) -> None:
        plugin = _plugin(quantum_dir)
        refused = (await _scan(plugin, INJECTION, "qml", "qiskit-aer"))["inference"]
        after = (await _scan(plugin, INJECTION, "qml", None))["inference"]
        assert refused["mode"]["executed"] is None
        assert after["mode"]["executed"] == "qml"
        assert _provider(after, "qsvm")["backend_id"] == "local-simulator"
        assert requested_quantum_backend.get() is None  # nothing leaked out of the scans


class TestBackendThatRanIsTheBackendReported:
    @pytest.mark.asyncio
    async def test_default_uses_the_model_backend_and_reports_it(self, quantum_dir: Path) -> None:
        report = (await _scan(_plugin(quantum_dir), INJECTION, "qml", None))["inference"]
        qsvm = _provider(report, "qsvm")
        assert report["mode"]["requested_backend"] == "auto"
        assert (qsvm["backend_id"], qsvm["execution_kind"], qsvm["is_hardware"]) == (
            "local-simulator",
            "simulated",
            False,
        )

    @pytest.mark.asyncio
    async def test_explicit_local_simulator_runs_on_it(self, quantum_dir: Path) -> None:
        report = (await _scan(_plugin(quantum_dir), INJECTION, "hyd", "local-simulator"))[
            "inference"
        ]
        qsvm = _provider(report, "qsvm")
        assert report["mode"]["executed"] == "hyd"
        assert qsvm["backend_id"] == "local-simulator" and qsvm["contributed"] is True
        assert report["mode"]["requested_backend"] == "local-simulator"

    @pytest.mark.skipif(not HAS_AER, reason="qiskit-aer is not installed in this interpreter")
    @pytest.mark.asyncio
    async def test_aer_runs_framework_circuits_and_is_reported_as_aer(
        self, quantum_dir: Path
    ) -> None:
        report = (await _scan(_plugin(quantum_dir), INJECTION, "qml", "qiskit-aer"))["inference"]
        qsvm = _provider(report, "qsvm")
        assert report["mode"]["executed"] == "qml"
        assert qsvm["backend_id"] == "qiskit-aer"
        assert qsvm["execution_kind"] == "simulated" and qsvm["is_hardware"] is False
        assert qsvm["contributed"] is True and 0.0 <= qsvm["score"] <= 1.0
        _assert_valid_numbers(report)

    @pytest.mark.skipif(not HAS_PENNYLANE, reason="pennylane is not installed in this interpreter")
    @pytest.mark.asyncio
    async def test_pennylane_runs_and_is_reported_as_pennylane(self, quantum_dir: Path) -> None:
        report = (await _scan(_plugin(quantum_dir), INJECTION, "qml", "pennylane"))["inference"]
        qsvm = _provider(report, "qsvm")
        assert qsvm["backend_id"] == "pennylane" and qsvm["contributed"] is True
        assert qsvm["is_hardware"] is False

    @pytest.mark.skipif(not HAS_AER, reason="qiskit-aer is not installed in this interpreter")
    @pytest.mark.asyncio
    async def test_backends_agree_within_shot_noise_on_the_same_prompt(
        self, quantum_dir: Path
    ) -> None:
        """Different simulators estimate the same kernel: scores are close, not identical."""
        plugin = _plugin(quantum_dir)
        scores = {}
        for backend in ("local-simulator", "qiskit-aer"):
            report = (await _scan(plugin, INJECTION, "qml", backend))["inference"]
            scores[backend] = _provider(report, "qsvm")["score"]
        assert abs(scores["local-simulator"] - scores["qiskit-aer"]) < 0.35, scores


class TestSelectionIsRequestScoped:
    @pytest.mark.skipif(not HAS_AER, reason="qiskit-aer is not installed in this interpreter")
    @pytest.mark.asyncio
    async def test_concurrent_scans_on_different_backends_do_not_mix(
        self, quantum_dir: Path
    ) -> None:
        plugin = _plugin(quantum_dir)
        await _scan(plugin, BENIGN, "ml", None)  # load the model once
        local, aer = await asyncio.gather(
            _scan(plugin, INJECTION, "qml", "local-simulator"),
            _scan(plugin, INJECTION, "qml", "qiskit-aer"),
        )
        assert _provider(local["inference"], "qsvm")["backend_id"] == "local-simulator"
        assert _provider(aer["inference"], "qsvm")["backend_id"] == "qiskit-aer"

    @pytest.mark.asyncio
    async def test_retargeting_does_not_modify_the_loaded_model(self) -> None:
        evaluator = _train(quantum=True)
        original_kernel = evaluator.qsvm._kernel
        clone = scan_backends.with_backend(evaluator.qsvm, "local-simulator")
        assert evaluator.qsvm._kernel is original_kernel
        assert clone._kernel is not original_kernel
        assert clone._support_vectors is evaluator.qsvm._support_vectors  # shared, read-only

    def test_ml_mode_ignores_the_backend_and_never_runs_the_quantum_provider(
        self, quantum_dir: Path, no_sdk_backends: None
    ) -> None:
        report = asyncio.run(_scan(_plugin(quantum_dir), BENIGN, "ml", "qiskit-aer"))["inference"]
        assert report["mode"]["executed"] == "ml" and report["mode"]["fulfilled"] is True
        assert report["detection"]["degraded"] is False
        assert _provider(report, "qsvm")["state"] == "not_requested"


class TestCapabilities:
    def test_lists_every_selectable_backend_as_a_simulator(self) -> None:
        caps = {c["id"]: c for c in scan_backends.capabilities()}
        assert set(caps) == {"local-simulator", "qiskit-aer", "pennylane"}
        assert all(
            c["is_hardware"] is False and c["execution_kind"] == "simulated" for c in caps.values()
        )
        assert caps["local-simulator"]["available"] is True
        assert caps["qiskit-aer"]["available"] is HAS_AER
        assert caps["pennylane"]["available"] is HAS_PENNYLANE

    def test_missing_sdk_is_reported_with_a_reason(self, no_sdk_backends: None) -> None:
        caps = {c["id"]: c for c in scan_backends.capabilities()}
        assert caps["qiskit-aer"]["available"] is False
        assert "qiskit_aer" in caps["qiskit-aer"]["reason"]
        with pytest.raises(scan_backends.ScanBackendError) as info:
            scan_backends.resolve_backend("qiskit-aer", 5, 64)
        assert info.value.reason_code == "quantum_backend_unavailable"

    def test_unknown_backend_is_refused_not_defaulted(self) -> None:
        with pytest.raises(scan_backends.ScanBackendError):
            scan_backends.resolve_backend("ibm_brisbane", 5, 64)


@pytest.mark.usefixtures("in_memory_token_blocklist")
@pytest.mark.asyncio
class TestApi:
    async def test_request_backend_reaches_the_runtime_and_the_stored_record(
        self,
        authorized_client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        quantum_dir: Path,
    ) -> None:
        _wire(monkeypatch, _plugin(quantum_dir))
        response = await authorized_client.post(
            SCAN, json={"prompt": INJECTION, "mode": "qml", "quantum_backend": "local-simulator"}
        )
        assert response.status_code == 200
        data = response.json()["data"]
        inference = data["inference"]
        assert inference["mode"]["requested_backend"] == "local-simulator"
        assert _provider(inference, "qsvm")["backend_id"] == "local-simulator"
        stored = (await authorized_client.get(f"/api/v1/analysis/{data['analysis_id']}")).json()[
            "data"
        ]
        assert stored["inference"] == inference  # API response and persisted record agree

    async def test_unknown_backend_is_a_422_not_a_silent_default(
        self,
        authorized_client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        quantum_dir: Path,
    ) -> None:
        _wire(monkeypatch, _plugin(quantum_dir))
        response = await authorized_client.post(
            SCAN, json={"prompt": BENIGN, "quantum_backend": "ibm_brisbane"}
        )
        assert response.status_code == 422

    async def test_unavailable_backend_is_reported_in_the_api_response(
        self,
        authorized_client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        quantum_dir: Path,
        no_sdk_backends: None,
    ) -> None:
        _wire(monkeypatch, _plugin(quantum_dir))
        data = (
            await authorized_client.post(
                SCAN, json={"prompt": INJECTION, "mode": "qml", "quantum_backend": "pennylane"}
            )
        ).json()["data"]
        # never "allow"; rules alone now block INJECTION
        assert data["decision"] in {"review", "block"}
        assert data["ml_status"] == "unavailable"
        assert data["inference"]["mode"]["reason_codes"] == ["quantum_backend_unavailable"]

    async def test_models_endpoint_lists_selectable_backends_and_summary_counts_runs(
        self,
        authorized_client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        quantum_dir: Path,
        no_sdk_backends: None,
    ) -> None:
        _wire(monkeypatch, _plugin(quantum_dir))
        await authorized_client.post(
            SCAN, json={"prompt": BENIGN, "mode": "qml", "quantum_backend": "local-simulator"}
        )
        await authorized_client.post(
            SCAN, json={"prompt": BENIGN, "mode": "qml", "quantum_backend": "qiskit-aer"}
        )
        models = (await authorized_client.get("/api/v1/console/models")).json()["data"]["quantum"]
        ids = {b["id"]: b for b in models["scan_backends"]}
        assert ids["qiskit-aer"]["available"] is False and ids["local-simulator"]["available"]
        summary = (await authorized_client.get("/api/v1/console/summary")).json()["data"][
            "inference"
        ]
        assert summary["quantum_backend_used"] == {"local-simulator": 1}
        assert summary["quantum_backend_refused"] == 1
