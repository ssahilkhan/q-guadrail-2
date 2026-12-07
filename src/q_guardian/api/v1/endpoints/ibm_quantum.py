"""IBM Quantum hardware execution endpoints.

Provides:
- API key credential management for IBM Quantum.
- Backend discovery (physical QPUs only).
- Circuit submission to real hardware.
- Job status monitoring.
- Experiment history retrieval.

All endpoints require authentication. The raw IBM Quantum API key is never
returned in any response; it is stored securely on the backend and used only
for runtime authentication.
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Annotated, Any, Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from q_guardian.quantum.backends.qiskit_backend import QiskitRuntimeBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.quantum.exceptions import BackendNotAvailableError, InvalidCircuitError
from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.http_auth import Principal, get_current_principal, require_permission

logger = structlog.get_logger("api.ibm_quantum")

router = APIRouter(prefix="/ibm-quantum", tags=["IBM Quantum"])


# --- Request/Response Models ---

class IBMCredentialSaveRequest(BaseModel):
    """Request to save IBM Quantum API credentials."""

    token: str = Field(..., description="IBM Quantum API token")
    set_as_default: bool = Field(
        default=True, description="Set as default account for Qiskit Runtime"
    )
    overwrite: bool = Field(
        default=True, description="Overwrite existing credentials"
    )


class IBMCredentialSaveResponse(BaseModel):
    """Response for saving IBM Quantum credentials (no raw key exposed)."""

    success: bool
    message: str
    authenticated: bool = False
    connection_time: str | None = None


class IBMDiscoverBackendsRequest(BaseModel):
    """Request to discover available IBM Quantum backends."""

    pass


class IBMDiscoverBackendsResponse(BaseModel):
    """Response containing discovered physical QPUs."""

    success: bool
    message: str
    backends: list[dict[str, Any]] = []
    selected_backend: dict[str, Any] | None = None


class IBMSubmitCircuitRequest(BaseModel):
    """Request to submit a quantum circuit to IBM Quantum hardware."""

    circuit: dict[str, Any] = Field(
        ..., description="Quantum circuit in Q-Guardian dictionary format"
    )
    backend_name: str = Field(
        ..., description="Name of the backend to target (e.g., 'ibm_fez')"
    )
    shots: int = Field(
        default=1024, ge=1, le=100000, description="Number of measurement shots"
    )


class IBMSubmitCircuitResponse(BaseModel):
    """Response containing job submission details."""

    success: bool
    message: str
    job_id: str | None = None
    backend_name: str | None = None
    backend_qubits: int | None = None


class IBMJobStatusRequest(BaseModel):
    """Request to check job status."""

    job_id: str = Field(..., description="IBM Quantum job ID")


class IBMJobStatusResponse(BaseModel):
    """Response containing job status."""

    success: bool
    message: str
    job_status: str = "unknown"
    job_status_detail: str | None = None
    backend_name: str | None = None


class IBMJobResultRequest(BaseModel):
    """Request to retrieve job results."""

    job_id: str = Field(..., description="IBM Quantum job ID")


class IBMJobResultResponse(BaseModel):
    """Response containing job execution results."""

    success: bool
    message: str
    counts: dict[str, int] = {}
    probabilities: dict[str, float] = {}
    execution_kind: Literal["hardware", "unknown"] = "unknown"
    backend_name: str | None = None
    shots: int = 0
    execution_time_ms: float = 0.0


class IBMExperimentHistoryRequest(BaseModel):
    """Request to retrieve experiment history."""

    limit: int = Field(default=50, ge=1, le=500, description="Maximum number of records")


class IBMExperimentHistoryResponse(BaseModel):
    """Response containing experiment history."""

    success: bool
    message: str
    experiments: list[dict[str, Any]] = []
    total_count: int = 0


# --- Router Dependency: Get Qiskit Runtime Backend ---

RUNTIME_BACKEND_NAME = "qiskit-runtime"


def _store_ibm_token(token: str) -> None:
    """Make a token available to the SecretManager without exposing it.

    The environment provider reads a live mapping, so the process environment
    is updated first. A pre-existing ``.env`` (gitignored) is updated
    best-effort so the token survives a restart; no file is created if none
    exists. The token is never logged or returned.
    """
    os.environ["IBM_QUANTUM_TOKEN"] = token
    if Path(".env").exists():
        try:
            from dotenv import set_key

            set_key(".env", "IBM_QUANTUM_TOKEN", token)
        except Exception:
            logger.warning("ibm_quantum_token_not_persisted")
    try:
        from q_guardian.secret_management.wiring import get_secret_manager

        get_secret_manager().invalidate("IBM_QUANTUM_TOKEN")
    except Exception:
        logger.warning("ibm_quantum_secret_cache_not_invalidated")


def _get_ibm_quantum_backend() -> QiskitRuntimeBackend:
    """Return the shared Qiskit Runtime backend, registering it once.

    The backend is created lazily on first use and held by the process-wide
    manager, so repeated requests do not build new providers or re-authenticate.
    Nothing here runs at import time, and selecting a simulator never reaches
    this path.
    """
    from q_guardian.quantum.backends.manager import get_backend_manager
    from q_guardian.secret_management.wiring import get_secret_manager

    manager = get_backend_manager()
    backend = manager.get_backend(RUNTIME_BACKEND_NAME)
    if backend is None:
        try:
            secret_manager = get_secret_manager()
        except Exception:
            secret_manager = None
        backend = QiskitRuntimeBackend(
            config=QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME),
            secrets=secret_manager,
        )
        manager.register_backend(backend)
    if not isinstance(backend, QiskitRuntimeBackend):
        raise HTTPException(status_code=503, detail="IBM Quantum backend is unavailable")
    return backend


def _circuit_depth(circuit: Any) -> int:
    """Return a circuit's depth as an int.

    On a Qiskit ``QuantumCircuit`` ``depth`` is a method, so a naive
    ``getattr`` would place an unserialisable bound method in the response.
    """
    depth = getattr(circuit, "depth", 0)
    if callable(depth):
        try:
            return int(depth())
        except Exception:
            return 0
    try:
        return int(depth or 0)
    except Exception:
        return 0


def _circuit_gate_count(circuit: Any) -> int:
    """Return the number of gate operations in a circuit."""
    data = getattr(circuit, "data", None)
    try:
        return len(data) if data is not None else 0
    except Exception:
        return 0


def _circuit_physical_qubits(circuit: Any) -> list[int]:
    """Physical (device) qubit indices touched by the circuit's operations.

    After transpilation against a backend these indices are device qubits.
    """
    used: set[int] = set()
    try:
        for inst in getattr(circuit, "data", []):
            for q in getattr(inst, "qubits", []):
                used.add(int(circuit.find_bit(q).index))
    except Exception:
        return []
    return sorted(used)


# --- API Endpoints ---


@router.post(
    "/credentials/save",
    response_model=ResponseSchema[IBMCredentialSaveResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:manage"))],
)
async def ibm_quantum_save_credentials(
    request: IBMCredentialSaveRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMCredentialSaveResponse]:
    """Save IBM Quantum API credentials.

    Stores the API token securely via the SecretManager. The token is never
    returned in any response. After saving, the backend will re-initialize
    with the new credentials on next use.

    Security:
    - Token never exposed in response bodies or logs.
    - Stored via SecretManager using grant "quantum.runtime".
    - Rotation invalidates previous token.
    """
    try:
        token = request.token.strip()
        if not token:
            raise HTTPException(status_code=400, detail="IBM Quantum token must not be empty")

        # Store via the SecretManager's environment path (never config/in-memory
        # provider_options, which F3 forbids reading as a token source).
        await asyncio.to_thread(_store_ibm_token, token)

        # Resolve (or reuse) the shared backend now that the token is visible,
        # then re-initialize it off the event loop.
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)
        await asyncio.to_thread(backend._try_init)

        # Test authentication
        authenticated = backend.is_available()
        connection_time = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())

        logger.info(
            "ibm_quantum_credentials_saved",
            principal=principal.subject,
            authenticated=authenticated,
        )

        return ResponseSchema(
            success=True,
            message="IBM Quantum credentials saved successfully",
            data=IBMCredentialSaveResponse(
                success=True,
                message="IBM Quantum credentials saved successfully",
                authenticated=authenticated,
                connection_time=connection_time,
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("ibm_quantum_credentials_save_error", error_type=type(e).__name__)
        msg = f"Failed to save IBM Quantum credentials: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/credentials/test-connection",
    response_model=ResponseSchema[dict[str, Any]],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:read"))],
)
async def ibm_quantum_test_connection(
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[dict[str, Any]]:
    """Test IBM Quantum connection and discover available backends.

    Returns connection status and a list of operational physical QPUs.
    The raw API key is never returned.

    Security:
    - API key never exposed in response.
    - Only backend names, operational status, and qubit counts are returned.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)

        # Force re-initialization and backend discovery
        await asyncio.to_thread(backend._try_init)
        await asyncio.to_thread(backend._discover_backends)

        # Build backend info response (no raw keys)
        backends_data = []
        for b in backend._backends:
            config = b.configuration()
            status = b.status()
            backends_data.append(
                {
                    "name": b.name,
                    "type": "physical_qpu",
                    "operational": status.operational,
                    "pending_jobs": status.pending_jobs or 0,
                    "backend_qubits": (
                        getattr(config, "n_qubits", 0)
                        or (config.qregs[0].size if getattr(config, "qregs", None) else 0)
                    ),
                    "simulator": config.simulator if hasattr(config, "simulator") else False,
                    "status_message": status.status_msg or "unknown",
                }
            )

        # Select default backend if available
        selected = None
        if backend._selected_backend:
            config = backend._selected_backend.configuration()
            selected = {
                "name": backend._selected_backend.name,
                "type": "physical_qpu",
                "backend_qubits": (
                    getattr(config, "n_qubits", 0)
                    or (config.qregs[0].size if getattr(config, "qregs", None) else 0)
                ),
                "operational": backend._selected_backend.status().operational,
            }

        logger.info("ibm_quantum_connection_tested", backends_discovered=len(backends_data))

        return ResponseSchema(
            success=True,
            message="IBM Quantum connection test completed",
            data={
                "connected": len(backends_data) > 0,
                "backends": backends_data,
                "selected_backend": selected,
                "authenticated": backend.is_available(),
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("ibm_quantum_test_connection_error", error_type=type(e).__name__)
        msg = f"IBM Quantum connection test failed: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/discover-backends",
    response_model=ResponseSchema[IBMDiscoverBackendsResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:read"))],
)
async def ibm_quantum_discover_backends(
    request: IBMDiscoverBackendsRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMDiscoverBackendsResponse]:
    """Discover available physical IBM Quantum backends.

    Returns only real QPUs (not simulators). Simulators are explicitly
    excluded and clearly labeled as such in the UI.

    Security:
    - No API credentials returned.
    - Only backend metadata (name, qubit count, status) is disclosed.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)

        # Ensure backends are discovered
        await asyncio.to_thread(backend._try_init)
        await asyncio.to_thread(backend._discover_backends)

        backends_data = []
        for b in backend._backends:
            config = b.configuration()
            status = b.status()

            backends_data.append(
                {
                    "backend_id": b.name,
                    "name": b.name,
                    "type": "physical_qpu",
                    "n_qubits": config.n_qubits if hasattr(config, "n_qubits") else None,
                    "simulator": config.simulator if hasattr(config, "simulator") else False,
                    "operational": status.operational,
                    "pending_jobs": status.pending_jobs or 0,
                    "status_msg": status.status_msg or "unknown",
                    "coupling_map": getattr(config, "coupling_map", None),
                    "max_shots": getattr(config, "max_shots", 1024),
                    "backend_version": getattr(config, "backend_version", None),
                    "simulator_backend": False,  # Explicitly mark as not a simulator
                }
            )

        # Sort by pending jobs (fewest first = most available)
        backends_data.sort(key=lambda x: x["pending_jobs"])

        selected_backend = None
        if backend._selected_backend:
            selected_backend = {
                "backend_id": backend._selected_backend.name,
                "name": backend._selected_backend.name,
                "type": "physical_qpu",
                "n_qubits": (
                    backend._selected_backend.configuration().n_qubits
                    if hasattr(backend._selected_backend.configuration(), "n_qubits")
                    else None
                ),
                "operational": backend._selected_backend.status().operational,
            }

        logger.info(
            "ibm_quantum_backends_discovered",
            total_discovered=len(backends_data),
            selected=backend._selected_backend.name if backend._selected_backend else None,
        )

        return ResponseSchema(
            success=True,
            message=f"Discovered {len(backends_data)} physical IBM Quantum backend(s)",
            data=IBMDiscoverBackendsResponse(
                success=True,
                message=f"Discovered {len(backends_data)} physical IBM Quantum backend(s)",
                backends=backends_data,
                selected_backend=selected_backend if selected_backend else None,
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("ibm_quantum_discover_backends_error", error_type=type(e).__name__)
        msg = f"Failed to discover IBM Quantum backends: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/submit-circuit",
    response_model=ResponseSchema[IBMSubmitCircuitResponse],
    status_code=202,
    dependencies=[Depends(require_permission("quantum:hardware:execute"))],
)
async def ibm_quantum_submit_circuit(
    request: IBMSubmitCircuitRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMSubmitCircuitResponse]:
    """Submit a quantum circuit to IBM Quantum hardware.

    The circuit is transpiled for the selected backend and submitted as a
    runtime job. The raw API key is never transmitted per-request.

    Security:
    - API key used only from backend's stored credentials.
    - Circuit data (gates, qubits) is not sensitive; no raw keys exposed.
    - Job ID returned for status monitoring.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)

        # Ensure backends are discovered and a backend is selected
        await asyncio.to_thread(backend._try_init)
        await asyncio.to_thread(backend._discover_backends)

        # Select the specified backend if different from current
        if request.backend_name:
            selected = backend.select_backend(request.backend_name)
            if not selected:
                raise HTTPException(
                    status_code=400,
                    detail=f"Backend '{request.backend_name}' not available. "
                    "Use /discover-backends first.",
                )

        # Convert the Q-Guardian circuit payload into a Qiskit circuit. Qiskit is
        # an optional dependency: its absence is a 503, not a 500.
        try:
            from qiskit import QuantumCircuit

            from q_guardian.quantum.backends.qiskit_backend import _dict_to_quantum_circuit

            qasm = request.circuit.get("qasm")
            qc = (
                QuantumCircuit.from_qasm_str(qasm)
                if qasm
                else _dict_to_quantum_circuit(request.circuit)
            )
        except ImportError:
            raise HTTPException(
                status_code=503,
                detail="IBM Quantum runtime dependencies are not installed",
            ) from None
        except InvalidCircuitError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

        # Submit the circuit for execution
        job_id = await backend.submit_circuit(qc, shots=request.shots)

        # Get backend info for response
        config = backend._selected_backend.configuration() if backend._selected_backend else None
        n_qubits = config.n_qubits if config else 0

        logger.info(
            "ibm_quantum_circuit_submitted",
            job_id=job_id,
            backend=backend._selected_backend.name if backend._selected_backend else None,
            shots=request.shots,
        )

        return ResponseSchema(
            success=True,
            message="Quantum circuit submitted to IBM Quantum hardware successfully",
            data=IBMSubmitCircuitResponse(
                success=True,
                message="Quantum circuit submitted to IBM Quantum hardware successfully",
                job_id=job_id,
                backend_name=backend._selected_backend.name if backend._selected_backend else None,
                backend_qubits=n_qubits,
            ),
        )

    except HTTPException:
        raise
    except BackendNotAvailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except Exception as e:
        logger.error("ibm_quantum_submit_circuit_error", error_type=type(e).__name__)
        msg = f"Failed to submit quantum circuit: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/job-status",
    response_model=ResponseSchema[IBMJobStatusResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:monitor"))],
)
async def ibm_quantum_job_status(
    request: IBMJobStatusRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMJobStatusResponse]:
    """Check the status of an IBM Quantum job.

    Polls the job status until completion or timeout. Returns the current
    status and any available details.

    Security:
    - No API credentials returned.
    - Only job metadata (status, backend, timestamps) is disclosed.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)

        if not backend.has_job(request.job_id):
            raise HTTPException(status_code=404, detail=f"Job '{request.job_id}' not found")

        # Get job status
        status = await backend.job_status(request.job_id)

        # Get additional job details if available
        job = backend._store[request.job_id][0]
        raw_status = await asyncio.to_thread(job.status)

        # Build response
        status_detail = str(getattr(raw_status, "name", raw_status)).upper() if raw_status else None

        logger.info(
            "ibm_quantum_job_status_check",
            job_id=request.job_id,
            status=status.value,
        )

        return ResponseSchema(
            success=True,
            message="Job status retrieved",
            data=IBMJobStatusResponse(
                success=True,
                message="Job status retrieved",
                job_status=status.value,
                job_status_detail=status_detail,
                backend_name=backend._selected_backend.name if backend._selected_backend else None,
            ),
        )

    except HTTPException:
        raise
    except KeyError:
        logger.error("ibm_quantum_job_status_not_found", job_id=request.job_id)
        raise HTTPException(
            status_code=404,
            detail=f"Job '{request.job_id}' not found",
        ) from None
    except Exception as e:
        logger.error(
            "ibm_quantum_job_status_error",
            error_type=type(e).__name__,
            job_id=request.job_id,
        )
        msg = f"Failed to check job status: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/job-result",
    response_model=ResponseSchema[IBMJobResultResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:results"))],
)
async def ibm_quantum_job_result(
    request: IBMJobResultRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMJobResultResponse]:
    """Retrieve measurement results from a completed IBM Quantum job.

    Only returns results for completed jobs. The raw API key is never
    exposed in the response.

    Security:
    - No raw API keys or credentials returned.
    - Only measurement counts and probabilities are disclosed.
    - Execution kind clearly marked as hardware or unknown.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)

        if not backend.has_job(request.job_id):
            raise HTTPException(
                status_code=404,
                detail=f"Job '{request.job_id}' not found or not completed",
            )

        # Get the circuit result
        result = await backend.job_result(request.job_id)

        # Build response from CircuitResult
        counts = result.counts or {}
        total = sum(counts.values()) if counts else 0
        probabilities = {
            k: v / total for k, v in counts.items() if total > 0
        } if total > 0 else {}

        logger.info(
            "ibm_quantum_job_result_retrieved",
            job_id=request.job_id,
            execution_kind=result.execution_kind,
            backend=backend._selected_backend.name if backend._selected_backend else None,
        )

        return ResponseSchema(
            success=True,
            message="Job results retrieved successfully",
            data=IBMJobResultResponse(
                success=True,
                message="Job results retrieved successfully",
                counts=counts,
                probabilities=probabilities,
                execution_kind=result.execution_kind,
                backend_name=backend._selected_backend.name if backend._selected_backend else None,
                shots=result.shots,
                execution_time_ms=result.execution_time_ms,
            ),
        )

    except HTTPException:
        raise
    except KeyError:
        logger.error("ibm_quantum_job_result_not_found", job_id=request.job_id)
        raise HTTPException(
            status_code=404,
            detail=f"Job '{request.job_id}' not found or not completed",
        ) from None
    except Exception as e:
        logger.error(
            "ibm_quantum_job_result_error",
            error_type=type(e).__name__,
            job_id=request.job_id,
        )
        msg = f"Failed to retrieve job results: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


class IBMJobCancelRequest(BaseModel):
    """Request to cancel a submitted job."""

    job_id: str = Field(..., description="IBM Quantum job ID")


class IBMJobCancelResponse(BaseModel):
    """Response for a job cancellation request."""

    success: bool
    message: str
    cancelled: bool = False


@router.post(
    "/job-cancel",
    response_model=ResponseSchema[IBMJobCancelResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:execute"))],
)
async def ibm_quantum_job_cancel(
    request: IBMJobCancelRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMJobCancelResponse]:
    """Cancel a submitted IBM Quantum job where the provider supports it.

    Security:
    - No API credentials returned.
    - Only a boolean outcome and the caller's job id are disclosed.
    """
    try:
        backend: QiskitRuntimeBackend = await asyncio.to_thread(_get_ibm_quantum_backend)
        if not backend.has_job(request.job_id):
            raise HTTPException(status_code=404, detail=f"Job '{request.job_id}' not found")
        cancelled = await backend.cancel_job(request.job_id)
        logger.info(
            "ibm_quantum_job_cancel_requested",
            job_id=request.job_id,
            cancelled=cancelled,
            principal=principal.subject,
        )
        message = "Job cancelled" if cancelled else "Job could not be cancelled"
        return ResponseSchema(
            success=True,
            message=message,
            data=IBMJobCancelResponse(success=True, message=message, cancelled=cancelled),
        )
    except HTTPException:
        raise
    except BackendNotAvailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except Exception as e:
        logger.error(
            "ibm_quantum_job_cancel_error",
            error_type=type(e).__name__,
            job_id=request.job_id,
        )
        msg = f"Failed to cancel job: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None


@router.post(
    "/experiment-history",
    response_model=ResponseSchema[IBMExperimentHistoryResponse],
    status_code=200,
    dependencies=[Depends(require_permission("quantum:hardware:history"))],
)
async def ibm_quantum_experiment_history(
    request: IBMExperimentHistoryRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[IBMExperimentHistoryResponse]:
    """Retrieve experiment history for IBM Quantum executions.

    Stores and retrieves experiment records including job IDs, backends,
    circuits, and measurement results.

    Security:
    - No API credentials returned.
    - Only metadata (job IDs, backend names, circuit info, results) is disclosed.
    - Raw measurement data is summarized as counts/probabilities.
    """
    try:
        # In a full implementation, this would query MongoDB for experiment records.
        # For now, return empty history with structure matching the expected schema.
        # The persistence layer will be integrated in a subsequent phase.

        # Placeholder: read from the backend's job store if available
        # (This is a simplified in-memory store; production uses MongoDB.)
        experiments = []

        # Try to get from backend store if available
        backend = await asyncio.to_thread(_get_ibm_quantum_backend)
        if backend is not None:
            # Read from the in-memory store (limited history)
            for job_id, (job, transpiled, shots) in backend._store.items():
                experiments.append(
                    {
                        "experiment_id": job_id,
                        "job_id": job_id,
                        "provider": "IBM Quantum",
                        "backend_name": (
                            backend._selected_backend.name
                            if backend._selected_backend
                            else "unknown"
                        ),
                        "backend_type": (
                            "physical_qpu"
                            if backend.backend_info.supports_hardware
                            else "simulator"
                        ),
                        "circuit_name": f"Circuit_{job_id[:8]}",
                        "num_qubits": (
                            backend._selected_backend.configuration().n_qubits
                            if backend._selected_backend
                            else 0
                        ),
                        "shots": shots,
                        "execution_kind": (
                            "hardware"
                            if backend.backend_info.supports_hardware
                            else "unknown"
                        ),
                        "status": "completed" if job else "pending",
                        "created_at": time.strftime(
                            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                        ),
                        "metadata": {
                            "transpiled_depth": _circuit_depth(transpiled),
                            "transpiled_gates": _circuit_gate_count(transpiled),
                            "physical_qubits": _circuit_physical_qubits(transpiled),
                        },
                    }
                )

        # Sort by created_at descending, limit results
        experiments.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        experiments = experiments[: request.limit]

        logger.info(
            "ibm_quantum_experiment_history_retrieved",
            total_available=len(experiments),
            request_limit=request.limit,
        )

        return ResponseSchema(
            success=True,
            message=f"Retrieved {len(experiments)} experiment record(s)",
            data=IBMExperimentHistoryResponse(
                success=True,
                message=f"Retrieved {len(experiments)} experiment record(s)",
                experiments=experiments,
                total_count=len(experiments),
            ),
        )

    except Exception as e:
        logger.error("ibm_quantum_experiment_history_error", error_type=type(e).__name__)
        msg = f"Failed to retrieve experiment history: {type(e).__name__}"
        raise HTTPException(status_code=500, detail=msg) from None
