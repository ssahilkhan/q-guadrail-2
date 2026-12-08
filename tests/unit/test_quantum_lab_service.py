"""Quantum Lab service: circuits, simulator execution, provenance and document safety."""

from __future__ import annotations

import pytest

from q_guardian.api.services import quantum_lab as lab


def test_catalog_lists_every_preset() -> None:
    ids = {p["id"] for p in lab.CIRCUIT_PRESETS}
    assert {"bell", "ghz", "qft", "angle", "zz", "pauli", "amplitude"} <= ids


@pytest.mark.parametrize("preset", sorted({p["id"] for p in lab.CIRCUIT_PRESETS}))
def test_every_preset_builds_a_valid_circuit(preset: str) -> None:
    built = lab.build_circuit(preset)
    assert built["circuit"]["num_qubits"] >= 1
    assert built["stats"]["gate_count"] == len(built["circuit"]["gates"])
    assert "q0:" in built["diagram"]


def test_unknown_preset_and_bad_sizes_are_rejected() -> None:
    with pytest.raises(lab.LabError):
        lab.build_circuit("nope")
    with pytest.raises(lab.LabError):
        lab.build_circuit("ghz", num_qubits=lab.MAX_LAB_QUBITS + 1)
    with pytest.raises(lab.LabError):
        lab.build_circuit("angle", features=[float("nan")])


async def test_bell_on_local_simulator_reports_simulated_provenance() -> None:
    circuit = lab.build_circuit("bell")["circuit"]
    result = await lab.run_circuit(circuit, "local-simulator", 2000, 7)
    assert set(result["counts"]) <= {"00", "11"}
    assert abs(result["counts"]["00"] - 1000) < 200
    assert result["execution_kind"] == "simulated"
    assert result["is_hardware"] is False


async def test_same_seed_is_reproducible() -> None:
    circuit = lab.build_circuit("ghz", num_qubits=3)["circuit"]
    a = await lab.run_circuit(circuit, "local-simulator", 512, 11)
    b = await lab.run_circuit(circuit, "local-simulator", 512, 11)
    assert a["counts"] == b["counts"]


@pytest.mark.parametrize("backend", ["ibm_quantum", "ibm_brisbane", "qiskit-runtime", ""])
async def test_hardware_or_unknown_backends_are_refused(backend: str) -> None:
    circuit = lab.build_circuit("bell")["circuit"]
    with pytest.raises(lab.LabError) as info:
        await lab.run_circuit(circuit, backend, 100, 1)
    assert info.value.status == 409


async def test_shots_and_qubits_are_capped() -> None:
    circuit = lab.build_circuit("bell")["circuit"]
    with pytest.raises(lab.LabError):
        await lab.run_circuit(circuit, "local-simulator", lab.MAX_LAB_SHOTS + 1, 1)
    big = {"num_qubits": lab.MAX_LAB_QUBITS + 1, "gates": [], "measurements": []}
    with pytest.raises(lab.LabError):
        await lab.run_circuit(big, "local-simulator", 10, 1)


async def test_invalid_circuit_is_a_client_error() -> None:
    bad = {
        "num_qubits": 2,
        "gates": [{"type": "teleport", "qubits": [0], "params": []}],
        "measurements": [0],
    }
    with pytest.raises(lab.LabError) as info:
        await lab.run_circuit(bad, "local-simulator", 10, 1)
    assert info.value.status == 422


def test_documents_are_whitelisted() -> None:
    for bad in ("../../.env", "..\\..\\.env", "pyproject.toml", "/etc/passwd"):
        with pytest.raises(lab.LabError) as info:
            lab.read_document(bad)
        assert info.value.status == 404


def test_overview_hardware_flag_matches_evidence() -> None:
    """The hardware flag must follow real on-disk evidence, never be hardcoded.

    The Lab's own runnable backends stay simulators-only; physical QPU
    execution, when present, is reported from the recorded IBM job artifact.
    """
    data = lab.overview()
    ibm = data["ibm"]
    if ibm["physical_qpu_execution_demonstrated"]:
        assert ibm["evidence"] and ibm["evidence"]["job_ids"]
        assert "simulator" not in ibm["evidence"]["backend"].lower()
    else:
        assert ibm["evidence"] is None
    assert all(not b["is_hardware"] for b in data["backends"])


async def test_unknown_model_is_rejected() -> None:
    with pytest.raises(lab.LabError) as info:
        await lab.compare("hello", "does_not_exist/model", "local-simulator")
    assert info.value.status in (400, 404)
