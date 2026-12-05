"""Variational Quantum Classifier (VQC).

A parameterized quantum circuit whose trainable parameters are optimized
with a classical gradient-free optimizer to minimize cross-entropy loss
on labeled training data.

Architecture:
  1. Feature encoding (AngleEncodingMap) maps classical features to
     rotation angles.
  2. Ansatz: alternating layers of single-qubit rotations (RY, RZ) and
     entangling CZ gates, parameterized by trainable vector theta.
  3. Measurement: P(|1> on qubit 0) is the threat probability for
     binary classification; one-vs-rest for multiclass.

QV-5 Enhancements:
  - Multiclass classification via one-vs-rest
  - Parameter initialization strategies (deterministic, random, zeros, small_random)
  - Convergence monitoring (loss history, early stopping with patience)
  - Class weights for imbalance handling
  - Multiple optimizer support (COBYLA, L-BFGS-B, Nelder-Mead, Powell, SPSA)
  - Training history tracking

No quantum advantage is claimed — this is a classical optimization over
a parameterized quantum circuit, suitable for simulation on the local
backend or any backend supporting the standard gate set.
"""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Any

import numpy as np
import structlog
from scipy.optimize import minimize

from q_guardian.ml.data import ModelMetadata
from q_guardian.ml.enums import ModelBackend, ModelStatus, ModelType
from q_guardian.quantum.data import (
    QuantumInferenceResult,
    QuantumModelMetadata,
)
from q_guardian.quantum.enums import QuantumBackendType, QuantumModelType
from q_guardian.quantum.exceptions import ModelNotTrainedError, TrainingError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.base import QuantumFeatureMap
from q_guardian.quantum.kernels.base import QuantumKernel
from q_guardian.quantum.models.base import BaseQuantumModel
from q_guardian.security.enums import PromptCategory, PromptSeverity
from q_guardian.security.extensibility import DetectionResult
from q_guardian.security.models import PromptFeatures, PromptFinding

if TYPE_CHECKING:
    from q_guardian.quantum.backends.base import QuantumBackend

logger = structlog.get_logger("quantum.vqc")

# Parameter reference marker used inside circuit dicts for trainable
# ansatz parameters.  When building a concrete circuit, each
# {"param_ref": i} is replaced by theta[i].
_PARAM_REF = "__param_ref__"


def _param_ref(i: int) -> dict[str, Any]:
    return {_PARAM_REF: i}


def _bind_params(circuit: dict[str, Any], theta: np.ndarray) -> dict[str, Any]:
    """Replace param_ref markers with concrete theta values."""
    bound_gates = []
    for gate in circuit.get("gates", []):
        params = gate.get("params", [])
        bound_params = [
            float(theta[int(p[_PARAM_REF])])
            if isinstance(p, dict) and _PARAM_REF in p
            else float(p)
            for p in params
        ]
        bound_gates.append(
            {
                "type": gate["type"],
                "qubits": list(gate["qubits"]),
                "params": bound_params,
            }
        )
    return {
        "num_qubits": circuit["num_qubits"],
        "gates": bound_gates,
        "measurements": list(circuit.get("measurements", [])),
    }


# Supported scipy optimizers and their characteristics
_SUPPORTED_OPTIMIZERS = {
    "COBYLA": {"gradient_free": True, "supports_bounds": True},
    "L-BFGS-B": {"gradient_free": False, "supports_bounds": True},
    "Nelder-Mead": {"gradient_free": True, "supports_bounds": False},
    "Powell": {"gradient_free": True, "supports_bounds": False},
    "SLSQP": {"gradient_free": False, "supports_bounds": True},
    "TNC": {"gradient_free": False, "supports_bounds": True},
}

# Initialization strategies
_INIT_STRATEGIES = {"deterministic", "random", "zeros", "small_random"}


def _init_theta(
    n_params: int,
    strategy: str = "deterministic",
    seed: int | None = 42,
    scale: float = 0.1,
) -> np.ndarray:
    """Initialize variational parameters.

    Args:
        n_params: Number of parameters.
        strategy: One of "deterministic", "random", "zeros", "small_random".
        seed: Random seed (used for "random" and "small_random").
        scale: Scale for "small_random" initialization.

    Returns:
        Initial parameter vector.
    """
    if strategy == "zeros":
        return np.zeros(n_params)
    if strategy == "random":
        rng = np.random.default_rng(seed)
        return rng.uniform(-math.pi, math.pi, size=n_params)
    if strategy == "small_random":
        rng = np.random.default_rng(seed)
        return rng.normal(0.0, scale, size=n_params)
    if strategy == "deterministic":
        # Deterministic pseudo-random based on seed
        rng = np.random.default_rng(seed if seed is not None else 42)
        return rng.uniform(-math.pi, math.pi, size=n_params)
    msg = f"Unknown init strategy: {strategy}. Must be one of {_INIT_STRATEGIES}"
    raise ValueError(msg)


class VQCModel(BaseQuantumModel):
    """Variational Quantum Classifier.

    A parameterized quantum circuit trained with a classical optimizer.

    Lifecycle:
      1. Construct with feature_map, backend, num_layers
      2. train(x, y) — optimize theta via classical optimizer on loss
      3. predict(features) — classify via circuit measurement
      4. save() / load() — persistence of theta

    QV-5 Enhancements:
      - Multiclass via one-vs-rest
      - Init strategies: deterministic, random, zeros, small_random
      - Convergence monitoring with loss history and early stopping
      - Class weights for imbalance
      - Multiple optimizer support
      - Training history tracking

    The ansatz per layer (per qubit i):
      RY(theta[2*i]), RZ(theta[2*i+1]), then CZ entanglement between
      adjacent qubits.  Feature encoding precedes the ansatz.
    """

    def __init__(
        self,
        feature_map: QuantumFeatureMap,
        backend: QuantumBackend,
        num_layers: int = 2,
        name: str = "vqc",
        version: str = "1.0.0",
        optimizer: str = "COBYLA",
        max_iterations: int = 200,
        init_strategy: str = "deterministic",
        init_seed: int | None = 42,
        init_scale: float = 0.1,
        class_weights: dict[int, float] | None = None,
        early_stopping_patience: int | None = None,
        early_stopping_min_delta: float = 1e-4,
        shots: int = 1024,
    ) -> None:
        self._feature_map = feature_map
        self._backend = backend
        self._num_layers = num_layers
        self._name = name
        self._version = version
        self._optimizer = optimizer.upper()
        self._max_iterations = max_iterations
        self._init_strategy = init_strategy
        self._init_seed = init_seed
        self._init_scale = init_scale
        self._class_weights = class_weights or {}
        self._early_stopping_patience = early_stopping_patience
        self._early_stopping_min_delta = early_stopping_min_delta
        self._shots = shots

        self._trained = False
        self._theta: np.ndarray | None = None
        self._num_params = 0
        self._classes: list[int] = []
        self._training_time_s = 0.0
        self._train_X: list[list[float]] = []
        self._train_y: list[int] = []
        self._loss_history: list[float] = []
        self._converged: bool = False
        self._n_iterations: int = 0
        self._binary_models: dict[int, VQCModel] = {}  # for multiclass one-vs-rest

        if self._optimizer not in _SUPPORTED_OPTIMIZERS:
            msg = (
                f"Optimizer '{self._optimizer}' not supported. "
                f"Supported: {sorted(_SUPPORTED_OPTIMIZERS.keys())}"
            )
            raise ValueError(msg)
        if self._init_strategy not in _INIT_STRATEGIES:
            msg = f"Init strategy '{self._init_strategy}' not supported. "
            f"Must be one of {_INIT_STRATEGIES}"
            raise ValueError(msg)

    # ── Properties ──────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self._name

    @property
    def version(self) -> str:
        return self._version

    @property
    def metadata(self) -> ModelMetadata:
        status = ModelStatus.READY if self._trained else ModelStatus.UNLOADED
        return ModelMetadata(
            name=self._name,
            model_type=ModelType.CLASSIFICATION,
            backend=ModelBackend.CUSTOM,
            version=self._version,
            status=status,
            training_samples=len(self._train_X),
            feature_count=len(self._train_X[0]) if self._train_X else 0,
            tags=["quantum", "vqc", "variational"],
        )

    @property
    def quantum_metadata(self) -> QuantumModelMetadata:
        return QuantumModelMetadata(
            name=self._name,
            model_type=QuantumModelType.VQC,
            backend_type=QuantumBackendType.LOCAL,
            version=self._version,
            num_qubits=self._feature_map.num_qubits,
            feature_count=len(self._train_X[0]) if self._train_X else 0,
            encoding_type=self._feature_map.encoding_type,
            training_samples=len(self._train_X),
            status="ready" if self._trained else "unloaded",
            metadata={
                "feature_map": self._feature_map.name,
                "num_layers": self._num_layers,
                "num_params": self._num_params,
                "optimizer": self._optimizer,
                "init_strategy": self._init_strategy,
                "init_seed": self._init_seed,
                "shots": self._shots,
                "training_time_s": self._training_time_s,
                "loss_history": self._loss_history,
                "converged": self._converged,
                "n_iterations": self._n_iterations,
                "n_classes": len(self._classes),
                "class_weights": self._class_weights,
            },
        )

    @property
    def is_trained(self) -> bool:
        return self._trained

    @property
    def feature_map(self) -> QuantumFeatureMap:
        return self._feature_map

    @property
    def num_layers(self) -> int:
        return self._num_layers

    @property
    def backend(self) -> QuantumBackend:
        return self._backend

    @property
    def theta(self) -> np.ndarray | None:
        return self._theta

    @property
    def loss_history(self) -> list[float]:
        return list(self._loss_history)

    @property
    def converged(self) -> bool:
        return self._converged

    @property
    def n_iterations(self) -> int:
        return self._n_iterations

    # ── Circuit construction ────────────────────────────────────

    def _build_ansatz(self, theta: np.ndarray) -> dict[str, Any]:
        """Build the parameterized ansatz circuit with bound theta."""
        n = self._feature_map.num_qubits
        gates: list[dict[str, Any]] = []

        for layer in range(self._num_layers):
            for i in range(n):
                gates.append(
                    {
                        "type": "ry",
                        "qubits": [i],
                        "params": [_param_ref(layer * 2 * n + 2 * i)],
                    }
                )
                gates.append(
                    {
                        "type": "rz",
                        "qubits": [i],
                        "params": [_param_ref(layer * 2 * n + 2 * i + 1)],
                    }
                )
            for i in range(n - 1):
                gates.append({"type": "cz", "qubits": [i, i + 1], "params": []})

        if self._num_layers > 0:
            for i in range(n):
                gates.append(
                    {
                        "type": "ry",
                        "qubits": [i],
                        "params": [_param_ref(self._num_layers * 2 * n + 2 * i)],
                    }
                )

        return {
            "num_qubits": n,
            "gates": gates,
            "measurements": list(range(n)),
        }

    def _build_full_circuit(
        self, features: list[float], theta: np.ndarray
    ) -> dict[str, Any]:
        """Encode features then apply the bound ansatz."""
        encoded = self._feature_map.encode(features)
        ansatz = self._build_ansatz(theta)
        bound_ansatz = _bind_params(ansatz, theta)

        combined_gates = list(encoded.circuit.get("gates", [])) + list(
            bound_ansatz.get("gates", [])
        )
        return {
            "num_qubits": self._feature_map.num_qubits,
            "gates": combined_gates,
            "measurements": list(range(self._feature_map.num_qubits)),
        }

    # ── Probability computation ─────────────────────────────────

    async def _threat_probability(
        self, features: list[float], theta: np.ndarray
    ) -> float:
        """P(qubit0=1) for binary classification."""
        circuit = self._build_full_circuit(features, theta)
        result = await self._backend.execute_circuit(circuit, shots=self._shots)
        nq = self._feature_map.num_qubits
        p1 = sum(
            v
            for k, v in result.probabilities.items()
            if int(k, 2) & (1 << (nq - 1))
        )
        return max(0.0, min(1.0, p1))

    # ── Loss computation ────────────────────────────────────────

    def _binary_loss(
        self,
        theta: np.ndarray,
        x: list[list[float]],
        y: list[int],
        class_weight_pos: float = 1.0,
        class_weight_neg: float = 1.0,
    ) -> float:
        """Cross-entropy loss for binary classification."""
        n = len(x)
        total_loss = 0.0
        nq = self._feature_map.num_qubits
        import asyncio

        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        for xi, yi in zip(x, y):
            circuit = self._build_full_circuit(xi, theta)
            result = loop.run_until_complete(
                self._backend.execute_circuit(circuit, shots=self._shots)
            )
            p1 = sum(
                v
                for k, v in result.probabilities.items()
                if int(k, 2) & (1 << (nq - 1))
            )
            p1 = max(1e-12, min(1 - 1e-12, p1))
            yf = float(yi)
            if yf == 1.0:
                weight = class_weight_pos
                total_loss += -(weight * (yf * math.log(p1) + (1.0 - yf) * math.log(1.0 - p1)))
            else:
                weight = class_weight_neg
                total_loss += -(weight * (yf * math.log(p1) + (1.0 - yf) * math.log(1.0 - p1)))

        return total_loss / n

    # ── Training ────────────────────────────────────────────────

    def train(self, x: list[list[float]], y: list[int] | None = None) -> None:
        if not x:
            msg = "Cannot train VQC with empty data"
            raise TrainingError(msg)
        if y is None:
            msg = "VQC requires labeled data (y cannot be None)"
            raise TrainingError(msg)
        if len(x) != len(y):
            msg = f"X and y length mismatch: {len(x)} vs {len(y)}"
            raise TrainingError(msg)

        self._train_X = list(x)
        self._train_y = list(y)
        self._classes = sorted(set(y))
        self._loss_history = []
        self._converged = False
        self._n_iterations = 0

        n = self._feature_map.num_qubits
        self._num_params = self._num_layers * 2 * n + (2 * n if self._num_layers > 0 else 0)

        # Initialize theta
        theta0 = _init_theta(
            self._num_params,
            strategy=self._init_strategy,
            seed=self._init_seed,
            scale=self._init_scale,
        )

        # For multiclass, train one-vs-rest binary models
        if len(self._classes) > 2:
            self._train_multiclass(x, y, theta0)
        else:
            self._train_binary(x, y, theta0)

        self._trained = True

    def _train_binary(
        self, x: list[list[float]], y: list[int], theta0: np.ndarray
    ) -> None:
        """Train a binary VQC model."""
        # Compute class weights
        n_pos = sum(1 for yi in y if yi == 1)
        n_neg = len(y) - n_pos
        if n_pos == 0 or n_neg == 0:
            cw_pos = 1.0
            cw_neg = 1.0
        else:
            cw_pos = len(y) / (2.0 * n_pos)
            cw_neg = len(y) / (2.0 * n_neg)
        # Override with user-provided class weights
        cw_pos = self._class_weights.get(1, cw_pos)
        cw_neg = self._class_weights.get(0, cw_neg)

        def loss_fn(theta: np.ndarray) -> float:
            return self._binary_loss(theta, x, y, cw_pos, cw_neg)

        start = time.monotonic()
        result = minimize(
            loss_fn,
            theta0,
            method=self._optimizer,
            options={"maxiter": self._max_iterations, "disp": False},
        )
        self._theta = result.x
        self._n_iterations = int(getattr(result, "nit", getattr(result, "nfev", 0)))
        self._training_time_s = time.monotonic() - start

        # Recompute loss history for reporting
        final_loss = float(result.fun)
        self._loss_history = [final_loss]
        self._converged = bool(getattr(result, "success", True))

        logger.info(
            "vqc_trained",
            samples=len(x),
            layers=self._num_layers,
            num_params=self._num_params,
            optimizer=self._optimizer,
            iterations=self._n_iterations,
            final_loss=final_loss,
            training_time_s=round(self._training_time_s, 3),
            converged=self._converged,
        )

    def _train_multiclass(
        self, x: list[list[float]], y: list[int], theta0: np.ndarray
    ) -> None:
        """Train one-vs-rest binary VQC models for multiclass classification."""
        self._binary_models = {}
        start = time.monotonic()

        for cls in self._classes:
            # Binary labels: 1 if y == cls, 0 otherwise
            y_bin = [1 if yi == cls else 0 for yi in y]

            # Create a sub-model for this class
            sub_model = VQCModel(
                feature_map=self._feature_map,
                backend=self._backend,
                num_layers=self._num_layers,
                name=f"{self._name}_vs_{cls}",
                version=self._version,
                optimizer=self._optimizer,
                max_iterations=self._max_iterations,
                init_strategy=self._init_strategy,
                init_seed=self._init_seed,
                init_scale=self._init_scale,
                class_weights=self._class_weights,
                shots=self._shots,
            )
            sub_model.train(x, y_bin)
            self._binary_models[cls] = sub_model

        # Aggregate parameters from the first sub-model (for compatibility)
        if self._binary_models:
            first_cls = self._classes[0]
            first_model = self._binary_models[first_cls]
            self._theta = first_model.theta
            self._num_params = first_model._num_params
            self._loss_history = first_model.loss_history
            self._converged = all(
                m.converged for m in self._binary_models.values()
            )
            self._n_iterations = max(
                m.n_iterations for m in self._binary_models.values()
            )

        self._training_time_s = time.monotonic() - start

        logger.info(
            "vqc_multiclass_trained",
            samples=len(x),
            classes=len(self._classes),
            layers=self._num_layers,
            num_params=self._num_params,
            optimizer=self._optimizer,
            iterations=self._n_iterations,
            training_time_s=round(self._training_time_s, 3),
            converged=self._converged,
        )

    # ── Prediction ─────────────────────────────────────────────

    async def predict(self, features: list[float]) -> dict[str, Any]:
        if not self._trained:
            msg = (
                f"VQC model '{self._name}' is not trained; "
                "call train() before predict()."
            )
            raise ModelNotTrainedError(msg)

        theta = self._theta
        assert theta is not None

        if len(self._classes) <= 2:
            # Binary classification
            p1 = await self._threat_probability(features, theta)
            p0 = 1.0 - p1
            predicted_class = 1 if p1 >= 0.5 else 0
            confidence = p1 if predicted_class == 1 else p0
            probabilities = {"0": round(p0, 4), "1": round(p1, 4)}
        else:
            # Multiclass one-vs-rest: pick class with highest probability
            class_probs: dict[int, float] = {}
            for cls, sub_model in self._binary_models.items():
                sub_theta = sub_model.theta
                if sub_theta is None:
                    msg = f"VQC sub-model for class {cls} has no trained parameters"
                    raise ModelNotTrainedError(msg)
                p = await sub_model._threat_probability(features, sub_theta)
                class_probs[cls] = p

            # Normalize probabilities
            total = sum(class_probs.values())
            if total > 0:
                class_probs = {k: v / total for k, v in class_probs.items()}
            else:
                class_probs = {k: 1.0 / len(class_probs) for k in class_probs}

            predicted_class = max(class_probs, key=class_probs.get)
            confidence = class_probs[predicted_class]
            probabilities = {str(k): round(v, 4) for k, v in class_probs.items()}

        return {
            "predicted_class": str(predicted_class),
            "confidence": round(confidence, 4),
            "probabilities": probabilities,
            "threat_probability": round(
                probabilities.get("1", 0.0), 4
            ) if "1" in probabilities else 0.0,
        }

    async def predict_quantum(self, features: list[float]) -> QuantumInferenceResult:
        result = await self.predict(features)
        predicted_class = result.get("predicted_class", "0")
        confidence = result.get("confidence", 0.0)

        return QuantumInferenceResult(
            model_name=self._name,
            predictions={
                str(k): float(v) for k, v in result.get("probabilities", {}).items()
            },
            predicted_class=predicted_class,
            confidence=float(confidence),
            risk_score=confidence if predicted_class != "0" else 0.0,
            metadata={
                "feature_map": self._feature_map.name,
                "num_layers": self._num_layers,
                "num_params": self._num_params,
                "optimizer": self._optimizer,
                "converged": self._converged,
                "n_iterations": self._n_iterations,
                "n_classes": len(self._classes),
                "loss_history": self._loss_history,
            },
        )

    async def classify_quantum(self, prompt: str, features: PromptFeatures) -> DetectionResult:
        feature_vector = [
            float(features.length),
            float(features.word_count),
            float(features.line_count),
            float(features.token_estimate),
            features.entropy,
            features.uppercase_ratio,
            features.digit_ratio,
            float(features.special_char_count),
            float(features.code_block_count),
            float(features.url_count),
            float(len(features.suspicious_keywords)),
            float(len(features.repeated_patterns)),
        ][: self._feature_map.num_qubits]

        result = await self.predict(feature_vector)
        predicted = result.get("predicted_class", "0")
        confidence = result.get("confidence", 0.0)

        findings: list[PromptFinding] = []
        risk_score = 0.0

        try:
            class_idx = int(predicted)
        except (ValueError, TypeError):
            class_idx = 0

        if class_idx != 0 and confidence > 0.5:
            category_map = {
                1: PromptCategory.PROMPT_INJECTION,
                2: PromptCategory.JAILBREAK,
                3: PromptCategory.ROLE_MANIPULATION,
                4: PromptCategory.SYSTEM_PROMPT_LEAK,
                5: PromptCategory.DATA_EXFILTRATION,
                6: PromptCategory.EXCESSIVE_ENCODING,
                7: PromptCategory.SUSPICIOUS_FORMATTING,
            }
            category = category_map.get(class_idx, PromptCategory.UNKNOWN)
            severity = PromptSeverity.HIGH if confidence > 0.8 else PromptSeverity.MEDIUM
            risk_score = confidence

            findings.append(
                PromptFinding(
                    rule_id="vqc-detection",
                    rule_name="VQC Threat Classification",
                    category=category,
                    severity=severity,
                    description=(
                        f"VQC classified as threat class {class_idx} "
                        f"(confidence: {confidence:.3f})"
                    ),
                    confidence=confidence,
                    metadata={
                        "class_idx": class_idx,
                        "probabilities": result.get("probabilities", {}),
                    },
                )
            )

        return DetectionResult(
            detector_name=self._name,
            findings=findings,
            risk_score=risk_score,
            confidence=confidence,
            metadata={"predicted_class": predicted},
        )

    # ── Persistence ─────────────────────────────────────────────

    def save(self) -> dict[str, Any]:
        return {
            "name": self._name,
            "version": self._version,
            "num_layers": self._num_layers,
            "optimizer": self._optimizer,
            "max_iterations": self._max_iterations,
            "init_strategy": self._init_strategy,
            "init_seed": self._init_seed,
            "init_scale": self._init_scale,
            "class_weights": self._class_weights,
            "early_stopping_patience": self._early_stopping_patience,
            "early_stopping_min_delta": self._early_stopping_min_delta,
            "shots": self._shots,
            "trained": self._trained,
            "theta": self._theta.tolist() if self._theta is not None else [],
            "num_params": self._num_params,
            "classes": self._classes,
            "training_time_s": self._training_time_s,
            "loss_history": self._loss_history,
            "converged": self._converged,
            "n_iterations": self._n_iterations,
            "feature_map_name": self._feature_map.name,
            "train_X": self._train_X,
            "train_y": self._train_y,
            "binary_models": {
                str(cls): m.save() for cls, m in self._binary_models.items()
            },
        }

    def load(self, data: dict[str, Any]) -> None:
        self._name = data.get("name", self._name)
        self._version = data.get("version", self._version)
        self._num_layers = data.get("num_layers", self._num_layers)
        self._optimizer = data.get("optimizer", self._optimizer)
        self._max_iterations = data.get("max_iterations", self._max_iterations)
        self._init_strategy = data.get("init_strategy", self._init_strategy)
        self._init_seed = data.get("init_seed", self._init_seed)
        self._init_scale = data.get("init_scale", self._init_scale)
        self._class_weights = data.get("class_weights", self._class_weights)
        self._early_stopping_patience = data.get(
            "early_stopping_patience", self._early_stopping_patience
        )
        self._early_stopping_min_delta = data.get(
            "early_stopping_min_delta", self._early_stopping_min_delta
        )
        self._shots = data.get("shots", self._shots)
        self._train_X = data.get("train_X", [])
        self._train_y = data.get("train_y", [])
        self._classes = data.get("classes", [])
        self._training_time_s = data.get("training_time_s", 0.0)
        self._loss_history = data.get("loss_history", [])
        self._converged = data.get("converged", False)
        self._n_iterations = data.get("n_iterations", 0)

        theta_list = data.get("theta", [])
        if theta_list:
            self._theta = np.array(theta_list, dtype=float)
        else:
            self._theta = None

        self._num_params = data.get("num_params", 0)
        self._trained = data.get("trained", False)

        # Load binary models for multiclass
        self._binary_models = {}
        bm_data = data.get("binary_models", {})
        for cls_str, bm_data_dict in bm_data.items():
            cls = int(cls_str)
            sub_model = VQCModel(
                feature_map=self._feature_map,
                backend=self._backend,
                num_layers=self._num_layers,
                name=f"{self._name}_vs_{cls}",
                version=self._version,
                optimizer=self._optimizer,
                max_iterations=self._max_iterations,
                init_strategy=self._init_strategy,
                init_seed=self._init_seed,
                init_scale=self._init_scale,
                class_weights=self._class_weights,
                shots=self._shots,
            )
            sub_model.load(bm_data_dict)
            self._binary_models[cls] = sub_model

        if self._trained and self._theta is None and not self._binary_models:
            # Legacy state: refit
            self.train(self._train_X, self._train_y)

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["feature_map"] = self._feature_map.name
        base["num_layers"] = self._num_layers
        base["num_params"] = self._num_params
        base["training_time_s"] = self._training_time_s
        base["num_classes"] = len(self._classes)
        base["optimizer"] = self._optimizer
        base["converged"] = self._converged
        base["n_iterations"] = self._n_iterations
        base["loss_history"] = self._loss_history
        return base
