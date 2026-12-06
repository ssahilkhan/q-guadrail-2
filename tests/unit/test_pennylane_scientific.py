"""Phase 4: PennyLane backend scientific correctness against closed-form results.

These run on the real PennyLane ``default.qubit`` simulator and skip only when it is absent.
Everything here is simulator execution; nothing claims hardware.
"""

from __future__ import annotations

import asyncio
import importlib.util
import math

import pytest

from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.exceptions import InvalidCircuitError

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("pennylane") is None, reason="pennylane not installed"
)


def _c(n: int, *gates: tuple[str, list[int], list[float]]) -> dict:
    return {
        "num_qubits": n,
        "gates": [{"type": t, "qubits": q, "params": p} for t, q, p in gates],
    }


def _freq(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    return {k: v / total for k, v in counts.items()}


async def test_ry_matches_closed_form_probability() -> None:
    theta = 1.1
    r = await PennyLaneBackend(QuantumBackendConfig(seed=3)).execute_circuit(
        _c(1, ("ry", [0], [theta])), shots=20000
    )
    p1 = _freq(r.counts).get("1", 0.0)
    assert abs(p1 - math.sin(theta / 2) ** 2) < 0.02  # ~4 sigma at 20k shots


async def test_ghz_has_only_all_zero_and_all_one() -> None:
    r = await PennyLaneBackend(QuantumBackendConfig(seed=1)).execute_circuit(
        _c(3, ("h", [0], []), ("cx", [0, 1], []), ("cx", [1, 2], [])), shots=4000
    )
    assert set(r.counts) <= {"000", "111"}
    assert abs(_freq(r.counts)["000"] - 0.5) < 0.05


async def test_probabilities_normalised_and_provenance_is_simulated() -> None:
    r = await PennyLaneBackend(QuantumBackendConfig(seed=2)).execute_circuit(
        _c(2, ("h", [0], []), ("h", [1], [])), shots=1000
    )
    assert math.isclose(sum(r.probabilities.values()), 1.0)
    assert (r.execution_kind, r.is_hardware, r.backend) == ("simulated", False, "pennylane")


async def test_same_seed_reproduces_counts() -> None:
    circ = _c(2, ("h", [0], []), ("cx", [0, 1], []))
    a = await PennyLaneBackend(QuantumBackendConfig(seed=7)).execute_circuit(circ, shots=500)
    b = await PennyLaneBackend(QuantumBackendConfig(seed=7)).execute_circuit(circ, shots=500)
    assert a.counts == b.counts


async def test_agrees_with_local_simulator_on_a_nontrivial_circuit() -> None:
    circ = _c(
        2,
        ("ry", [0], [0.7]),
        ("rx", [1], [1.9]),
        ("cx", [0, 1], []),
        ("rz", [1], [0.4]),
        ("h", [1], []),
    )
    pl = await PennyLaneBackend(QuantumBackendConfig(seed=5)).execute_circuit(circ, shots=30000)
    sim = await LocalSimulatorBackend(num_qubits=2, seed=5).execute_circuit(
        circ, shots=30000
    )
    fp, fs = _freq(pl.counts), _freq(sim.counts)
    for key in set(fp) | set(fs):
        assert abs(fp.get(key, 0.0) - fs.get(key, 0.0)) < 0.03, key


@pytest.mark.parametrize("shots", [0, -1, 65537, True, 1.5])
async def test_invalid_shots_rejected(shots) -> None:
    with pytest.raises(InvalidCircuitError):
        await PennyLaneBackend().execute_circuit(_c(1, ("h", [0], [])), shots=shots)


@pytest.mark.parametrize(
    "circuit",
    [
        _c(1, ("nope", [0], [])),
        _c(1, ("h", [3], [])),
        _c(2, ("cx", [0, 0], [])),
        _c(1, ("rx", [0], [float("nan")])),
        _c(1, ("rx", [0], [])),
        {"num_qubits": 0, "gates": []},
        {"gates": []},
        "not a circuit",
    ],
)
async def test_malformed_circuits_rejected_without_execution(circuit) -> None:
    with pytest.raises(InvalidCircuitError):
        await PennyLaneBackend().execute_circuit(circuit, shots=8)


async def test_configured_qubit_count_does_not_cap_circuit_width() -> None:
    # The rule-engine hardening release changed the contract: the SWAP-test kernel circuits (11 qubits for
    # 5 features) are wider than the default configuration, so only `max_circuit_qubits` caps the width.
    # Circuits above that maximum are still rejected: see test_circuit_above_max_qubits_rejected in
    # test_pennylane_backend.py.
    b = PennyLaneBackend(QuantumBackendConfig(num_qubits=2))
    r = await b.execute_circuit(_c(3, ("h", [0], [])), shots=8)
    assert sum(r.counts.values()) == 8
    assert (r.execution_kind, r.is_hardware) == ("simulated", False)


async def test_execution_does_not_block_the_event_loop() -> None:
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.001)
            ticks += 1

    t = asyncio.create_task(ticker())
    await PennyLaneBackend(QuantumBackendConfig(num_qubits=16, seed=1)).execute_circuit(
        _c(16, *[(g, [i], [0.3] if g == "rx" else []) for g in ("h", "rx") * 6 for i in range(16)]),
        shots=1000,
    )
    t.cancel()
    assert ticks > 0


def _pl_kernel(n: int = 2, shots: int = 8192):
    from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator

    fm = AngleEncodingMap(num_qubits=n)
    return fm, QuantumKernelEstimator(
        fm, PennyLaneBackend(QuantumBackendConfig(num_qubits=2 * n + 1, seed=11)), shots=shots
    )


def test_pennylane_kernel_matches_closed_form_symmetric_and_psd() -> None:
    import numpy as np

    fm, kernel = _pl_kernel()
    xs = [[0.1, 0.4], [1.2, 0.3], [2.0, 1.7], [0.6, 2.4]]
    k = np.array(kernel.compute_kernel_matrix(xs))
    ang = [[g["params"][0] for g in fm.encode(v).circuit["gates"]] for v in xs]
    exact = np.array(
        [[math.prod(math.cos((a - b) / 2) ** 2 for a, b in zip(p, q)) for q in ang] for p in ang]
    )
    assert exact.min() < 0.9  # the points are genuinely different: not a vacuous comparison
    assert np.allclose(k, k.T, atol=1e-9)
    assert np.allclose(np.diag(k), 1.0, atol=0.02)
    assert np.max(np.abs(k - exact)) < 0.04  # shot noise only
    assert np.linalg.eigvalsh((k + k.T) / 2).min() > -0.05


async def test_qsvm_on_pennylane_backend_learns_and_labels_simulated() -> None:
    from q_guardian.quantum.models.qsvm import QSVMModel

    fm, kernel = _pl_kernel(shots=4096)
    model = QSVMModel(kernel=kernel, feature_map=fm)
    x = [[0.1, 0.2], [0.2, 0.1], [0.15, 0.25], [2.6, 2.7], [2.7, 2.5], [2.5, 2.6]]
    model.train(x, [0, 0, 0, 1, 1, 1])
    assert (await model.predict([0.12, 0.18]))["predicted_class"] == "0"
    assert (await model.predict([2.6, 2.6]))["predicted_class"] == "1"
    meta = model.quantum_metadata.metadata
    assert (meta["execution_kind"], meta["is_hardware"], meta["backend_type"]) == (
        "simulated",
        False,
        "pennylane",
    )


@pytest.mark.parametrize(
    "circuit",
    [
        {"num_qubits": 1, "gates": [{"type": ["h"], "qubits": [0]}]},  # unhashable type
        {"num_qubits": 1, "gates": [{"type": {"h": 1}, "qubits": [0]}]},
        _c(1, ("rx", [0], [10**400])),  # overflows float
        _c(1, ("rx", [0], [True])),  # bool is not an angle
        _c(1, ("rx", [0], ["1.0"])),
        _c(25, ("h", [0], [])),  # beyond the hard qubit limit, whatever the config says
        _c(1, *[("h", [0], [])] * 10_001),  # beyond the hard gate limit
    ],
)
async def test_resource_and_type_abuse_raises_invalid_circuit_error(circuit) -> None:
    b = PennyLaneBackend(QuantumBackendConfig(num_qubits=100))
    with pytest.raises(InvalidCircuitError):
        await b.execute_circuit(circuit, shots=8)


async def test_numpy_numeric_params_accepted_consistently() -> None:
    import numpy as np

    for v in (np.float32(0.5), np.float64(0.5), np.int64(1), 1, 0.5):
        r = await PennyLaneBackend(QuantumBackendConfig(seed=1)).execute_circuit(
            _c(1, ("rx", [0], [v])), shots=8
        )
        assert sum(r.counts.values()) == 8
