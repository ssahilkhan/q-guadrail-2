"""Quantum Lab service: models, circuits, simulator execution, comparison and research results.

Everything here is *simulator-only*. Circuits run on the built-in local simulator, Qiskit Aer
or PennyLane (via :func:`q_guardian.evaluation.scan_backends.resolve_backend`), which refuses to
return a hardware backend. IBM physical QPU execution lives in the separate, explicitly gated
``/ibm-quantum`` endpoints and is never invoked from here.

Nothing is fabricated: model metrics, experiment tables and evidence notes are read from the
artifact files that were produced by the original experiments, and every execution result is
labelled with the provenance the backend itself reported.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import random
import re
import threading
import time
from pathlib import Path  # noqa: TC003
from typing import Any

import structlog

from q_guardian.api.services.artifacts import artifacts_root
from q_guardian.evaluation.scan_backends import ScanBackendError, capabilities, resolve_backend

logger = structlog.get_logger("api.quantum_lab")

MAX_LAB_QUBITS = 12
MAX_LAB_SHOTS = 8192
_LABEL_RE = re.compile(r"[A-Za-z0-9_.-]+")

CIRCUIT_PRESETS: list[dict[str, Any]] = [
    {
        "id": "bell",
        "label": "Bell pair",
        "description": "H + CNOT: two maximally entangled qubits, expect ~50/50 on 00 and 11.",
        "default_qubits": 2,
        "uses_features": False,
    },
    {
        "id": "ghz",
        "label": "GHZ state",
        "description": "Entangles N qubits into (|0..0> + |1..1>)/sqrt(2).",
        "default_qubits": 4,
        "uses_features": False,
    },
    {
        "id": "qft",
        "label": "Quantum Fourier transform",
        "description": "QFT on a basis-state input; demonstrates controlled-phase structure.",
        "default_qubits": 3,
        "uses_features": False,
    },
    {
        "id": "angle",
        "label": "Angle-encoding feature map",
        "description": "Ry(pi*x) per feature (the encoding used by the shipped QSVM models).",
        "default_qubits": 5,
        "uses_features": True,
    },
    {
        "id": "zz",
        "label": "ZZ feature map",
        "description": "Ry layers with entangling CZ gates between neighbouring qubits.",
        "default_qubits": 4,
        "uses_features": True,
    },
    {
        "id": "pauli",
        "label": "Pauli feature map",
        "description": "Pauli-rotation encoding with entanglement.",
        "default_qubits": 4,
        "uses_features": True,
    },
    {
        "id": "amplitude",
        "label": "Amplitude encoding",
        "description": "Encodes a normalised feature vector into state amplitudes.",
        "default_qubits": 3,
        "uses_features": True,
    },
]
_PRESET_IDS = {p["id"] for p in CIRCUIT_PRESETS}


class LabError(Exception):
    """A lab request is invalid. ``status`` is the suggested HTTP status."""

    def __init__(self, message: str, status: int = 400, code: str = "lab_error") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


# ── file helpers ───────────────────────────────────────────────────────────────────────────


def _root() -> Path:
    return artifacts_root()


def _read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(_root().resolve()).as_posix()
    except ValueError:
        return path.name


# ── models ─────────────────────────────────────────────────────────────────────────────────


def _model_dirs() -> list[tuple[str, Path]]:
    base = _root() / "artifacts"
    found: list[tuple[str, Path]] = []
    if not base.is_dir():
        return found
    for child in sorted(base.iterdir()):
        model_dir = child / "model"
        if (model_dir / "hybrid_evaluator.joblib").is_file():
            found.append((f"{child.name}/model", model_dir))
    return found


def list_models() -> list[dict[str, Any]]:
    """Inventory of trained model bundles, with real metadata read from their artifacts."""
    from q_guardian.security.artifact_integrity import is_trusted_hash, sha256_file

    out: list[dict[str, Any]] = []
    for label, model_dir in _model_dirs():
        params = _read_json(model_dir / "params.json") or {}
        config = _read_json(model_dir.parent / "training_config.json") or {}
        joblib_path = model_dir / "hybrid_evaluator.joblib"
        trusted = False
        with contextlib.suppress(OSError):
            trusted = is_trusted_hash(sha256_file(joblib_path))
        providers = [
            pid
            for pid in (params.get("provider_weights") or {})
            if pid != "qsvm" or params.get("quantum")
        ]
        validation = config.get("validation_circuit_kernel") or {}
        circuit = config.get("circuit") or {}
        entry: dict[str, Any] = {
            "id": label,
            "name": model_dir.parent.name,
            "kind": "hybrid" if params.get("quantum") else "classical",
            "quantum": bool(params.get("quantum")),
            "providers": providers,
            "provider_weights": params.get("provider_weights") or {},
            "quantum_feature_count": params.get("quantum_feature_count")
            if params.get("quantum")
            else None,
            "quantum_shots": params.get("quantum_shots") if params.get("quantum") else None,
            "size_bytes": joblib_path.stat().st_size if joblib_path.exists() else 0,
            "trusted": trusted,
            "has_model_card": (model_dir.parent / "MODEL_CARD.md").is_file(),
            "circuit": {
                "encoding": circuit.get("encoding"),
                "kernel": circuit.get("kernel"),
                "qubits_per_register": circuit.get("qubits_per_register"),
                "kernel_circuit_qubits": circuit.get("kernel_circuit_qubits"),
                "classically_simulable": circuit.get("classically_simulable"),
            }
            if circuit
            else None,
            "training": {
                "created_utc": config.get("created_utc"),
                "pool_size": (config.get("dataset") or {}).get("pool_size"),
                "qsvm_rows": (config.get("training") or {}).get("qsvm_rows"),
                "train_seconds": (config.get("training") or {}).get("train_seconds"),
                "backend": (config.get("backend") or {}).get("provider"),
                "is_hardware": (config.get("backend") or {}).get("is_hardware"),
            }
            if config
            else None,
            "validation": {
                "auc": validation.get("auc"),
                "accuracy": validation.get("accuracy"),
                "n": validation.get("n"),
            }
            if validation
            else None,
            "kernel_validity": (config.get("kernel_validity") or {}).get(
                "sampled_vs_exact_mean_abs_error"
            )
            if config
            else None,
        }
        out.append(entry)
    return out


# ── circuits ───────────────────────────────────────────────────────────────────────────────


def _clamp_qubits(n: int) -> int:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n > MAX_LAB_QUBITS:
        raise LabError(f"num_qubits must be an integer between 1 and {MAX_LAB_QUBITS}")
    return n


def _default_features(n: int, seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    return [round(rng.uniform(0.05, 0.95), 3) for _ in range(n)]


def build_circuit(
    preset: str, num_qubits: int | None = None, features: list[float] | None = None
) -> dict[str, Any]:
    """Build a named circuit as a framework circuit dict plus a readable description."""
    if preset not in _PRESET_IDS:
        raise LabError(f"unknown circuit preset '{preset}'", code="unknown_preset")
    default_n = next(p["default_qubits"] for p in CIRCUIT_PRESETS if p["id"] == preset)
    n = _clamp_qubits(num_qubits if num_qubits is not None else default_n)
    gates: list[dict[str, Any]] = []
    used_features: list[float] | None = None

    if preset == "bell":
        n = 2
        gates = [
            {"type": "h", "qubits": [0], "params": []},
            {"type": "cx", "qubits": [0, 1], "params": []},
        ]
    elif preset == "ghz":
        n = max(n, 2)
        gates = [{"type": "h", "qubits": [0], "params": []}] + [
            {"type": "cx", "qubits": [i, i + 1], "params": []} for i in range(n - 1)
        ]
    elif preset == "qft":
        # QFT of |0..01>. The simulator's ``cz`` gate takes a phase, so it acts as the
        # controlled-phase CP(theta) the textbook QFT needs.
        gates = [{"type": "x", "qubits": [n - 1], "params": []}]
        for target in range(n):
            gates.append({"type": "h", "qubits": [target], "params": []})
            for control in range(target + 1, n):
                phase = math.pi / (2 ** (control - target))
                gates.append({"type": "cz", "qubits": [control, target], "params": [phase]})
        for i in range(n // 2):
            gates.append({"type": "swap", "qubits": [i, n - 1 - i], "params": []})
    else:
        from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap
        from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
        from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap
        from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap

        used_features = (
            list(features) if features else _default_features(n if preset != "amplitude" else 2**n)
        )
        if any(
            (not isinstance(v, (int, float))) or isinstance(v, bool) or not math.isfinite(v)
            for v in used_features
        ):
            raise LabError("features must be finite numbers")
        try:
            if preset == "angle":
                mapper: Any = AngleEncodingMap(num_qubits=n)
            elif preset == "zz":
                mapper = ZZFeatureMap(num_qubits=n)
            elif preset == "pauli":
                mapper = PauliFeatureMap(num_qubits=n)
            else:
                mapper = AmplitudeEncodingMap(num_qubits=n)
            encoded = mapper.encode([float(v) for v in used_features])
        except LabError:
            raise
        except Exception as exc:
            raise LabError(f"could not encode features: {type(exc).__name__}: {exc}") from None
        circuit = encoded.circuit
        if not isinstance(circuit, dict):
            raise LabError("this feature map does not emit a framework circuit dict", 422)
        n = int(circuit.get("num_qubits", n))
        gates = list(circuit.get("gates", []))

    circuit_dict = {"num_qubits": n, "gates": gates, "measurements": list(range(n))}
    return {
        "preset": preset,
        "circuit": circuit_dict,
        "features": used_features,
        "stats": circuit_stats(circuit_dict),
        "diagram": render_ascii(circuit_dict),
    }


def circuit_stats(circuit: dict[str, Any]) -> dict[str, Any]:
    gates = circuit.get("gates", [])
    counts: dict[str, int] = {}
    free = [0] * int(circuit.get("num_qubits", 0))
    for gate in gates:
        counts[gate["type"]] = counts.get(gate["type"], 0) + 1
        qubits = [q for q in gate["qubits"] if isinstance(q, int) and 0 <= q < len(free)]
        if qubits:
            layer = max(free[q] for q in qubits) + 1
            for q in qubits:
                free[q] = layer
    return {
        "num_qubits": circuit.get("num_qubits"),
        "gate_count": len(gates),
        "depth": max(free) if free else 0,
        "gate_histogram": counts,
        "two_qubit_gates": sum(1 for g in gates if len(g["qubits"]) > 1),
    }


def render_ascii(circuit: dict[str, Any], max_columns: int = 40) -> str:
    """Text circuit diagram: one row per qubit, one column per gate (truncated if long)."""
    n = int(circuit.get("num_qubits", 0))
    rows = [f"q{i}: " for i in range(n)]
    shown = circuit.get("gates", [])[:max_columns]
    for gate in shown:
        gtype = str(gate["type"]).upper()
        qubits = gate["qubits"]
        for i in range(n):
            if i in qubits:
                if len(qubits) == 1:
                    cell = f"[{gtype}]"
                else:
                    cell = "(*)" if i == qubits[0] else f"[{gtype}]"
            else:
                cell = "-"
            rows[i] += "─" + cell.center(5, "─") if cell != "-" else "─" + "─" * 5
    if len(circuit.get("gates", [])) > max_columns:
        rows = [r + "─…" for r in rows]
    rows = [r + "─[M]" for r in rows]
    return "\n".join(rows)


async def run_circuit(
    circuit: dict[str, Any], backend_id: str, shots: int, seed: int | None
) -> dict[str, Any]:
    """Execute a circuit dict on a *simulator* backend and report real provenance."""
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= MAX_LAB_SHOTS:
        raise LabError(f"shots must be an integer between 1 and {MAX_LAB_SHOTS}")
    n = _clamp_qubits(circuit.get("num_qubits") if isinstance(circuit, dict) else -1)
    try:
        backend = await asyncio.to_thread(resolve_backend, backend_id, n, shots, seed)
    except ScanBackendError as exc:
        raise LabError(str(exc), 409, exc.reason_code) from None
    started = time.monotonic()
    try:
        result = await backend.execute_circuit(circuit, shots=shots)
    except Exception as exc:
        from q_guardian.quantum.exceptions import InvalidCircuitError

        if isinstance(exc, InvalidCircuitError):
            raise LabError(f"invalid circuit: {exc}", 422, "invalid_circuit") from None
        logger.warning("lab_run_failed", error_type=type(exc).__name__)
        raise LabError(f"execution failed: {type(exc).__name__}", 500, "execution_failed") from None
    elapsed_ms = round((time.monotonic() - started) * 1000, 2)
    counts = dict(result.counts)
    top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:64]
    return {
        "backend": result.backend or backend_id,
        "requested_backend": backend_id,
        "execution_kind": result.execution_kind,
        "is_hardware": bool(result.is_hardware),
        "backend_type": result.backend_type,
        "shots": result.shots,
        "seed": seed,
        "counts": dict(top),
        "probabilities": {k: round(v, 6) for k, v in list(result.probabilities.items())[:64]},
        "distinct_outcomes": len(counts),
        "execution_time_ms": result.execution_time_ms,
        "wall_time_ms": elapsed_ms,
        "stats": circuit_stats(circuit),
        "provenance_note": (
            "Simulated execution. No physical quantum hardware was used."
            if not result.is_hardware
            else "Hardware execution."
        ),
    }


# ── compare classical / quantum / hybrid ───────────────────────────────────────────────────

_evaluators: dict[str, Any] = {}
_evaluators_lock = threading.Lock()


def _load_evaluator(model_id: str) -> Any:
    if not _LABEL_RE.fullmatch(model_id.replace("/", "_")) or ".." in model_id:
        raise LabError("invalid model id", 400, "invalid_model")
    known = dict(_model_dirs())
    if model_id not in known:
        raise LabError(f"unknown model '{model_id}'", 404, "unknown_model")
    with _evaluators_lock:
        cached = _evaluators.get(model_id)
    if cached is not None:
        return cached
    from q_guardian.evaluation.pipeline import HybridEvaluator
    from q_guardian.exceptions.base import SecurityError

    try:
        evaluator = HybridEvaluator.load_state(known[model_id], trusted_root=_root() / "artifacts")
    except SecurityError as exc:
        raise LabError(f"model artifact rejected: {exc}", 422, "model_rejected") from None
    with _evaluators_lock:
        return _evaluators.setdefault(model_id, evaluator)


def _provider_row(entry: dict[str, Any], scores: dict[str, float]) -> dict[str, Any]:
    pid = entry["provider_id"]
    return {
        "provider_id": pid,
        "valid": bool(entry.get("is_valid")),
        "score": round(scores[pid], 4) if pid in scores else None,
        "execution_kind": entry.get("execution_kind"),
        "backend": entry.get("backend") or None,
        "is_hardware": bool(entry.get("is_hardware")),
        "note": entry.get("error") or None,
    }


async def compare(
    prompt: str, model_id: str, backend_id: str, threshold: float = 0.5
) -> dict[str, Any]:
    """Score one prompt with classical-only, quantum-only and hybrid fusion on the same model."""
    from q_guardian.evaluation.pipeline import QUANTUM_PROVIDER
    from q_guardian.security.inference_contract import requested_quantum_backend

    if not prompt.strip():
        raise LabError("prompt must not be empty")
    evaluator = await asyncio.to_thread(_load_evaluator, model_id)
    provider_ids = list(evaluator.provider_ids())
    has_quantum = QUANTUM_PROVIDER in provider_ids
    classical_ids = {p for p in provider_ids if p != QUANTUM_PROVIDER}

    token = requested_quantum_backend.set(backend_id)
    try:
        modes: list[tuple[str, set[str] | None]] = [("classical", classical_ids)]
        if has_quantum:
            modes += [("quantum", {QUANTUM_PROVIDER}), ("hybrid", None)]
        results: dict[str, Any] = {}
        provider_rows: dict[str, dict[str, Any]] = {}
        for name, include in modes:
            started = time.monotonic()
            scores, report, valid = await evaluator.score_text_inference(prompt, include)
            elapsed = round((time.monotonic() - started) * 1000, 1)
            fused = scores.get("fusion")
            results[name] = {
                "mode": name,
                "valid": bool(valid),
                "score": round(fused, 4) if (valid and fused is not None) else None,
                "decision": ("threat" if fused >= threshold else "benign")
                if (valid and fused is not None)
                else "unavailable",
                "providers": sorted(include) if include is not None else provider_ids,
                "latency_ms": elapsed,
            }
            for entry in report:
                provider_rows[entry["provider_id"]] = _provider_row(entry, scores)
    finally:
        requested_quantum_backend.reset(token)

    return {
        "prompt_chars": len(prompt),
        "model": model_id,
        "model_has_quantum_provider": has_quantum,
        "quantum_backend": backend_id if has_quantum else None,
        "threshold": threshold,
        "modes": results,
        "providers": list(provider_rows.values()),
        "provenance_note": (
            "All quantum scoring ran on a simulator; no hardware was used. Scores are model "
            "outputs for this single prompt, not accuracy or quantum-advantage claims."
        ),
    }


# ── research results ───────────────────────────────────────────────────────────────────────

_METRIC_KEYS = (
    "accuracy",
    "precision",
    "recall",
    "f1",
    "fpr",
    "fnr",
    "avg_latency_ms",
    "total",
    "successful",
    "confusion_matrix",
)


def experiments() -> dict[str, Any]:
    """Real experiment results found under ``artifacts/experiments`` and ``research/``."""
    root = _root()
    out: dict[str, Any] = {"suites": [], "notes": []}

    exp50 = root / "research" / "experiments" / "quantum_prompt_detection_50"
    metrics = _read_json(exp50 / "EXPERIMENT_METRICS.json")
    if isinstance(metrics, dict):
        rows = []
        for mode, m in metrics.items():
            if not isinstance(m, dict):
                continue
            rows.append({"mode": mode, **{k: m[k] for k in _METRIC_KEYS if k in m}})
        out["suites"].append(
            {
                "id": "prompt-detection-50",
                "title": "Classical vs quantum vs hybrid — 50-prompt detection study",
                "kind": "mode-comparison",
                "source": _rel(exp50 / "EXPERIMENT_METRICS.json"),
                "report": _rel(exp50 / "EXPERIMENT_REPORT.md")
                if (exp50 / "EXPERIMENT_REPORT.md").is_file()
                else None,
                "rows": rows,
                "caveat": (
                    "50 prompts (25 benign / 25 attack); small sample, simulator backends only."
                ),
            }
        )

    multi = _read_json(root / "artifacts" / "experiments" / "qsvm_multiseed" / "summary.json")
    if isinstance(multi, dict) and isinstance(multi.get("models"), dict):
        grouped: dict[str, dict[str, Any]] = {}
        for key, stats in multi["models"].items():
            parts = key.split(".")
            if len(parts) != 3 or not isinstance(stats, dict):
                continue
            split, model, metric = parts
            grouped.setdefault(f"{split}:{model}", {"split": split, "model": model})[metric] = {
                "mean": round(stats.get("mean", 0.0), 4),
                "sd": round(stats.get("sd", 0.0), 4),
                "ci95": [round(x, 4) for x in stats.get("ci95", [])],
            }
        out["suites"].append(
            {
                "id": "qsvm-multiseed",
                "title": f"QSVM vs classical baselines — {multi.get('n_seeds', '?')} seeds",
                "kind": "multiseed",
                "source": "artifacts/experiments/qsvm_multiseed/summary.json",
                "rows": list(grouped.values()),
                "caveat": (
                    "Mean ± sd over random seeds with 95% CIs as computed in the original run."
                ),
            }
        )

    qsvm_eval = _read_json(
        root / "artifacts" / "experiments" / "qsvm_evaluation" / "qsvm_evaluation.json"
    )
    if isinstance(qsvm_eval, dict):
        out["suites"].append(
            {
                "id": "qsvm-evaluation",
                "title": "QSVM evaluation (early baseline)",
                "kind": "raw",
                "source": "artifacts/experiments/qsvm_evaluation/qsvm_evaluation.json",
                "data": qsvm_eval,
                "caveat": "Earlier, small-training-set run; kept for provenance.",
            }
        )

    exp_dir = root / "artifacts" / "experiments"
    if exp_dir.is_dir():
        out["other_experiments"] = sorted(p.name for p in exp_dir.iterdir() if p.is_dir())
    if not out["suites"]:
        out["notes"].append(
            "No experiment result files were found next to this installation. "
            "Run from the Q-Guardian repository to see the recorded research results."
        )
    docs = []
    for rel in (
        "research/experiments/quantum_prompt_detection_50/EXPERIMENT_REPORT.md",
        "research/experiments/quantum_prompt_detection_50/BACKEND_EXECUTION_EVIDENCE.md",
        "research/experiments/quantum_prompt_detection_50/INDEPENDENT_AUDIT.md",
        "research/experiments/quantum_integration_phase3/QUANTUM_PHASE3_VERIFICATION.md",
        "artifacts/quantum_model_v2_phase3/training_config.json",
        "artifacts/campaign_model_v2/MODEL_CARD.md",
    ):
        if (root / rel).is_file():
            docs.append(rel)
    out["documents"] = docs
    return out


def read_document(rel_path: str, max_chars: int = 60000) -> dict[str, Any]:
    """Return one of the whitelisted research documents (never an arbitrary path)."""
    allowed = set(experiments()["documents"])
    if rel_path not in allowed:
        raise LabError("document not available", 404, "unknown_document")
    path = _root() / rel_path
    text = path.read_text(encoding="utf-8", errors="replace")
    return {"path": rel_path, "truncated": len(text) > max_chars, "content": text[:max_chars]}


# ── overview ───────────────────────────────────────────────────────────────────────────────


def _hardware_evidence() -> dict[str, Any]:
    """Summarise recorded physical-QPU evidence, if any exists on disk.

    The Lab's own scoring still runs on simulators; real QPU executions happen
    through the gated IBM endpoints. Those runs persist job evidence under
    ``artifacts/hardware_runs/real_qpu_5prompts.json``. The overview reports the
    flag from that evidence rather than asserting a fixed "never ran" claim.
    """
    summary: dict[str, Any] = {
        "physical_qpu_execution_demonstrated": False,
        "evidence": None,
    }
    try:
        from q_guardian.api.services.artifacts import artifacts_root

        path = artifacts_root() / "artifacts" / "hardware_runs" / "real_qpu_5prompts.json"
        if not path.is_file():
            return summary
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        backend = str(data.get("backend") or "")
        prompts = data.get("prompts") or []
        job_ids = [p.get("job_id") for p in prompts if p.get("job_id")]
        if "simulator" in backend.lower() or not job_ids:
            return summary
        return {
            "physical_qpu_execution_demonstrated": True,
            "evidence": {
                "backend": backend,
                "shots": data.get("shots"),
                "prompts": len(job_ids),
                "job_ids": job_ids,
                "artifact": "artifacts/hardware_runs/real_qpu_5prompts.json",
            },
        }
    except Exception:  # evidence is advisory; never break the overview
        return summary


def overview() -> dict[str, Any]:
    import os

    from q_guardian.quantum.enums import EncodingType  # noqa: F401
    from q_guardian.quantum.fusion.strategies import IMPLEMENTED_STRATEGIES

    models = list_models()
    evidence = _hardware_evidence()
    ibm_note = (
        f"Physical IBM QPU execution is demonstrated: {evidence['evidence']['prompts']} "
        f"prompt run(s) on '{evidence['evidence']['backend']}' "
        f"({', '.join(evidence['evidence']['job_ids'])}). Lab scoring still runs on simulators; "
        "hardware runs go through the gated IBM endpoints."
        if evidence["evidence"]
        else (
            "IBM Quantum hardware is an optional additional backend. Simulator execution "
            "is demonstrated; no physical QPU result evidence artifact was found."
        )
    )
    return {
        "models": models,
        "backends": capabilities(),
        "feature_maps": [p for p in CIRCUIT_PRESETS if p["uses_features"]],
        "circuit_presets": CIRCUIT_PRESETS,
        "fusion_strategies": sorted(IMPLEMENTED_STRATEGIES),
        "limits": {"max_qubits": MAX_LAB_QUBITS, "max_shots": MAX_LAB_SHOTS},
        "ibm": {
            "integration_present": True,
            "credentials_configured": bool(os.environ.get("IBM_QUANTUM_TOKEN")),
            "physical_qpu_execution_demonstrated": evidence[
                "physical_qpu_execution_demonstrated"
            ],
            "evidence": evidence["evidence"],
            "note": ibm_note,
        },
        "provenance_policy": (
            "Every execution reports whether it was simulated or ran on hardware. Lab scoring "
            "runs simulators; physical QPU execution is evidenced by recorded IBM job IDs."
        ),
    }
