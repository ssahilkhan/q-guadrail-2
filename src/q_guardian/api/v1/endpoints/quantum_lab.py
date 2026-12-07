"""Quantum Lab endpoints: models, circuits, simulator runs, comparison and research results.

Simulator-only by construction (see :mod:`q_guardian.api.services.quantum_lab`). IBM hardware
stays behind the separate ``/ibm-quantum`` endpoints.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from q_guardian.api.services import quantum_lab as lab
from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.http_auth import require_permission

router = APIRouter()


class BuildCircuitRequest(BaseModel):
    preset: str = Field(description="Circuit preset id (see /quantum/overview)")
    num_qubits: int | None = Field(default=None, ge=1, le=lab.MAX_LAB_QUBITS)
    features: list[float] | None = Field(default=None, max_length=4096)


class RunCircuitRequest(BaseModel):
    preset: str | None = Field(default=None, description="Build and run a preset")
    num_qubits: int | None = Field(default=None, ge=1, le=lab.MAX_LAB_QUBITS)
    features: list[float] | None = Field(default=None, max_length=4096)
    circuit: dict[str, Any] | None = Field(
        default=None, description="Explicit framework circuit dict instead of a preset"
    )
    backend: str = Field(
        default="local-simulator", description="local-simulator|qiskit-aer|pennylane"
    )
    shots: int = Field(default=1024, ge=1, le=lab.MAX_LAB_SHOTS)
    seed: int | None = Field(default=42, ge=0, le=2**31 - 1)


class CompareRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    model: str = Field(default="quantum_model_v2_phase3/model")
    backend: str = Field(default="local-simulator")
    threshold: float = Field(default=0.5, ge=0.0, le=1.0)


def _raise(exc: lab.LabError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail={"code": exc.code, "message": str(exc)})


@router.get(
    "/overview",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:read"))],
)
async def overview() -> ResponseSchema[dict[str, Any]]:
    """Models, simulator backends, feature maps, fusion strategies and IBM status."""
    import asyncio

    data = await asyncio.to_thread(lab.overview)
    return ResponseSchema(success=True, message="Quantum lab overview", data=data)


@router.post(
    "/circuits/build",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:read"))],
)
async def build_circuit(body: BuildCircuitRequest) -> ResponseSchema[dict[str, Any]]:
    """Build a preset circuit and return its gates, statistics and a text diagram."""
    try:
        data = lab.build_circuit(body.preset, body.num_qubits, body.features)
    except lab.LabError as exc:
        raise _raise(exc) from None
    return ResponseSchema(success=True, message="Circuit built", data=data)


@router.post(
    "/circuits/run",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:run"))],
)
async def run_circuit(body: RunCircuitRequest) -> ResponseSchema[dict[str, Any]]:
    """Run a circuit on a simulator and report measurement counts with provenance."""
    try:
        if body.circuit is not None:
            circuit = body.circuit
            built: dict[str, Any] | None = None
        elif body.preset:
            built = lab.build_circuit(body.preset, body.num_qubits, body.features)
            circuit = built["circuit"]
        else:
            raise lab.LabError("provide either 'preset' or 'circuit'")
        result = await lab.run_circuit(circuit, body.backend, body.shots, body.seed)
        if built is not None:
            result["preset"] = built["preset"]
            result["diagram"] = built["diagram"]
            result["features"] = built["features"]
    except lab.LabError as exc:
        raise _raise(exc) from None
    return ResponseSchema(success=True, message="Circuit executed on a simulator", data=result)


@router.post(
    "/compare",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:run"))],
)
async def compare(body: CompareRequest) -> ResponseSchema[dict[str, Any]]:
    """Score one prompt with classical-only, quantum-only and hybrid fusion."""
    try:
        data = await lab.compare(body.prompt, body.model, body.backend, body.threshold)
    except lab.LabError as exc:
        raise _raise(exc) from None
    return ResponseSchema(success=True, message="Comparison complete", data=data)


@router.get(
    "/experiments",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:read"))],
)
async def experiments() -> ResponseSchema[dict[str, Any]]:
    """Recorded research results (read from the original experiment artifacts)."""
    import asyncio

    data = await asyncio.to_thread(lab.experiments)
    return ResponseSchema(success=True, message="Experiment results", data=data)


@router.get(
    "/documents",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("quantum:lab:read"))],
)
async def document(path: str) -> ResponseSchema[dict[str, Any]]:
    """Read one whitelisted research document (report, audit, model card)."""
    try:
        data = lab.read_document(path)
    except lab.LabError as exc:
        raise _raise(exc) from None
    return ResponseSchema(success=True, message="Document", data=data)
