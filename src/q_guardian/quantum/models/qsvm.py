"""QSVMModel — Quantum Support Vector Machine for threat classification.

Production-quality quantum SVM that uses quantum kernels for
classification. Depends only on Phase 1 abstractions — never
imports Qiskit or any quantum SDK directly.

QV-5 Enhancements:
  - PSD validation and eigenvalue clipping for kernel conditioning
  - Configurable soft-margin C parameter
  - Support vector pruning (retain only non-zero dual coefficients)
  - Kernel matrix conditioning report
  - Deterministic training with configurable random seed
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import numpy as np
import structlog
from sklearn.svm import SVC

from q_guardian.ml.data import ModelMetadata
from q_guardian.ml.enums import ModelBackend, ModelStatus, ModelType
from q_guardian.quantum.data import (
    QuantumInferenceResult,
    QuantumModelMetadata,
)
from q_guardian.quantum.enums import QuantumBackendType, QuantumModelType
from q_guardian.quantum.exceptions import ModelNotTrainedError, TrainingError
from q_guardian.quantum.models.base import BaseQuantumModel
from q_guardian.security.enums import PromptCategory, PromptSeverity
from q_guardian.security.extensibility import DetectionResult
from q_guardian.security.models import PromptFeatures, PromptFinding

if TYPE_CHECKING:
    from q_guardian.quantum.feature_maps.base import QuantumFeatureMap
    from q_guardian.quantum.kernels.base import QuantumKernel

logger = structlog.get_logger("quantum.qsvm")

THREAT_CATEGORIES = [
    "benign",
    "prompt_injection",
    "jailbreak",
    "role_manipulation",
    "system_prompt_leak",
    "data_exfiltration",
    "excessive_encoding",
    "suspicious_formatting",
]


def _condition_kernel_matrix(
    k_mat: np.ndarray,
    ridge: float = 1e-10,
    eigen_floor: float = 1e-12,
) -> tuple[np.ndarray, dict[str, float]]:
    """Condition a kernel matrix to be numerically PSD.

    Performs eigenvalue decomposition, clips negative eigenvalues to
    ``eigen_floor``, and adds a small ridge term for numerical stability.
    Returns the conditioned matrix and a diagnostics dict.

    Args:
        k_mat: Raw kernel matrix.
        ridge: Ridge (Tikhonov) regularization added to diagonal.
        eigen_floor: Minimum eigenvalue floor.

    Returns:
        Tuple of (conditioned_matrix, diagnostics).
    """
    eigenvals, eigenvecs = np.linalg.eigh(k_mat)
    min_eigen_raw = float(eigenvals[0])
    max_eigen_raw = float(eigenvals[-1])

    # Clip negative eigenvalues
    eigenvals_clipped = np.clip(eigenvals, eigen_floor, None)

    # Reconstruct
    k_conditioned = (eigenvecs * eigenvals_clipped) @ eigenvecs.T

    # Add ridge for numerical stability
    k_conditioned = k_conditioned + ridge * np.eye(k_mat.shape[0])

    # Symmetrize to remove numerical asymmetry
    k_conditioned = (k_conditioned + k_conditioned.T) / 2.0

    eigenvals_after, _ = np.linalg.eigh(k_conditioned)
    min_eigen_after = float(eigenvals_after[0])
    condition_number = float(max_eigen_raw / max(eigen_floor, abs(min_eigen_raw)))

    diagnostics = {
        "min_eigen_raw": min_eigen_raw,
        "max_eigen_raw": max_eigen_raw,
        "min_eigen_after": min_eigen_after,
        "condition_number": condition_number,
        "ridge": ridge,
        "eigen_floor": eigen_floor,
        "num_negative_eigen_raw": int(np.sum(eigenvals < -1e-12)),
    }

    return k_conditioned, diagnostics


class QSVMModel(BaseQuantumModel):
    """Quantum Support Vector Machine for threat classification.

    Uses a quantum kernel to map data into a high-dimensional quantum
    feature space, then applies classical SVM decision logic on top.

    The quantum kernel is computed by a pluggable QuantumKernel, which
    in turn uses a QuantumFeatureMap and a QuantumBackend. All three
    are injected at construction time — no imports needed.

    QV-5 Enhancements:
      - PSD validation and eigenvalue clipping for kernel conditioning
      - Configurable soft-margin C parameter
      - Support vector pruning (retain only non-zero dual coefficients)
      - Kernel matrix conditioning diagnostics

    Lifecycle:
      1. Construct with kernel + feature_map + backend
      2. train(x, y) — compute kernel matrix + fit decision boundary
      3. predict(features) — classify via kernel similarity
      4. save(path) / load(path) — persistence
    """

    # Class-level default: checkpoints pickled before calibration existed are unpickled without
    # running __init__, and must keep the original (uncalibrated) behaviour.
    _platt: tuple[float, float] | None = None

    def __init__(
        self,
        kernel: QuantumKernel,
        feature_map: QuantumFeatureMap,
        name: str = "qsvm",
        version: str = "1.0.0",
        C: float = 1.0,  # noqa: N803 - SVM regularization constant; public keyword argument
        kernel_ridge: float = 1e-10,
        eigen_floor: float = 1e-12,
        psd_validation: bool = True,
        random_state: int | None = 42,
    ) -> None:
        self._kernel = kernel
        self._feature_map = feature_map
        self._name = name
        self._version = version
        self._C = C
        self._kernel_ridge = kernel_ridge
        self._eigen_floor = eigen_floor
        self._psd_validation = psd_validation
        self._random_state = random_state
        self._trained = False
        self._train_X: list[list[float]] = []
        self._train_y: list[int] = []
        self._support_vectors: list[list[float]] = []
        self._support_labels: list[int] = []
        # One row of signed coefficients (alpha_j * y_j) and one intercept per binary SVM.
        self._dual_coeffs: list[list[float]] = []
        self._intercepts: list[float] = []
        self._classes: list[int] = []
        self._training_time_s: float = 0.0
        self._kernel_time_s: float = 0.0
        self._kernel_matrix: list[list[float]] = []
        self._conditioning_diagnostics: dict[str, Any] = {}
        # Optional Platt scaling (a, b) of the binary SVM margin: P(class 1) = sigmoid(a*d + b).
        # None keeps the original behaviour (softmax of the raw margin, uncalibrated).
        self._platt: tuple[float, float] | None = None

    # ── Properties ──────────────────────────────────────────────

    @property
    def calibration(self) -> dict[str, float] | None:
        """Fitted Platt-scaling parameters, or None when the margins are uncalibrated."""
        return None if self._platt is None else {"a": self._platt[0], "b": self._platt[1]}

    def set_calibration(self, a: float, b: float) -> None:
        """Install Platt scaling parameters (they must have been fitted on held-out rows)."""
        if len(self._classes) != 2:
            msg = "Platt calibration is only defined for a binary QSVM"
            raise TrainingError(msg)
        if not (np.isfinite(a) and np.isfinite(b)) or a <= 0:
            msg = f"invalid Platt parameters a={a}, b={b} (a must be positive and finite)"
            raise TrainingError(msg)
        self._platt = (float(a), float(b))

    def fit_calibration(self, x: list[list[float]], y: list[int]) -> dict[str, float]:
        """Fit Platt scaling on rows that were NOT used to train the SVM, and install it."""
        from sklearn.linear_model import LogisticRegression

        if not self._trained or len(self._classes) != 2:
            msg = "calibration needs a trained binary QSVM"
            raise TrainingError(msg)
        if len(x) != len(y) or len(set(y)) < 2:
            msg = "calibration rows must pair with labels and contain both classes"
            raise TrainingError(msg)
        positive = self._classes[1]
        margins = np.array([[self._decision_scores(row)[positive]] for row in x])
        fit = LogisticRegression(C=1e3).fit(margins, (np.array(y) == positive).astype(int))
        self.set_calibration(float(fit.coef_[0][0]), float(fit.intercept_[0]))
        return {"a": self._platt[0], "b": self._platt[1]}  # type: ignore[index]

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
            tags=["quantum", "qsvm"],
        )

    def _provenance(self) -> dict[str, Any]:
        """How this model's kernel was executed; never claims hardware without evidence."""
        backend = getattr(self._kernel, "backend", None)
        if backend is None:
            return {"execution_kind": "unknown", "backend_type": "", "is_hardware": False}
        p = backend.provenance()
        return {**p, "is_hardware": p["execution_kind"] == "hardware"}

    @property
    def quantum_metadata(self) -> QuantumModelMetadata:
        backend = getattr(self._kernel, "backend", None)
        return QuantumModelMetadata(
            name=self._name,
            model_type=QuantumModelType.QSVM,
            backend_type=(
                backend.backend_info.backend_type
                if backend is not None
                else QuantumBackendType.LOCAL
            ),
            version=self._version,
            num_qubits=self._feature_map.num_qubits,
            feature_count=len(self._train_X[0]) if self._train_X else 0,
            encoding_type=self._feature_map.encoding_type,
            training_samples=len(self._train_X),
            status="ready" if self._trained else "unloaded",
            metadata={
                "kernel": self._kernel.name,
                "feature_map": self._feature_map.name,
                "num_support_vectors": len(self._support_vectors),
                "training_time_s": self._training_time_s,
                "kernel_time_s": self._kernel_time_s,
                "C": self._C,
                "psd_validation": self._psd_validation,
                "conditioning": self._conditioning_diagnostics,
                "degenerate_single_class": len(self._classes) == 1,
                **self._provenance(),
            },
        )

    @property
    def is_trained(self) -> bool:
        return self._trained

    @property
    def kernel(self) -> QuantumKernel:
        return self._kernel

    @property
    def feature_map(self) -> QuantumFeatureMap:
        return self._feature_map

    @property
    def support_vectors(self) -> list[list[float]]:
        return list(self._support_vectors)

    @property
    def support_labels(self) -> list[int]:
        return list(self._support_labels)

    @property
    def bias(self) -> float:
        """Intercept of the first binary SVM (0.0 when there is none)."""
        return self._intercepts[0] if self._intercepts else 0.0

    @property
    def classes(self) -> list[int]:
        return list(self._classes)

    @property
    def C(self) -> float:  # noqa: N802 - SVM regularization constant; public attribute
        return self._C

    @property
    def conditioning_diagnostics(self) -> dict[str, Any]:
        return dict(self._conditioning_diagnostics)

    # ── Training ────────────────────────────────────────────────

    def train(self, x: list[list[float]], y: list[int] | None = None) -> None:
        if not x:
            msg = "Cannot train QSVM with empty data"
            raise TrainingError(msg)
        if y is None:
            msg = "QSVM requires labeled data (y cannot be None)"
            raise TrainingError(msg)
        if len(x) != len(y):
            msg = f"X and y length mismatch: {len(x)} vs {len(y)}"
            raise TrainingError(msg)

        start = time.monotonic()
        self._train_X = list(x)
        self._train_y = list(y)
        self._classes = sorted(set(y))

        kernel_start = time.monotonic()
        self._kernel_matrix = self._kernel.compute_kernel_matrix(x)
        self._kernel_time_s = time.monotonic() - kernel_start

        # Condition the kernel matrix for numerical stability
        k_mat = np.array(self._kernel_matrix, dtype=np.float64)
        if self._psd_validation:
            k_mat, self._conditioning_diagnostics = _condition_kernel_matrix(
                k_mat,
                ridge=self._kernel_ridge,
                eigen_floor=self._eigen_floor,
            )
            logger.info(
                "kernel_conditioning",
                min_eigen_raw=self._conditioning_diagnostics["min_eigen_raw"],
                min_eigen_after=self._conditioning_diagnostics["min_eigen_after"],
                num_negative=self._conditioning_diagnostics["num_negative_eigen_raw"],
                condition_number=self._conditioning_diagnostics["condition_number"],
            )
        else:
            self._conditioning_diagnostics = {
                "psd_validation": False,
                "ridge": self._kernel_ridge,
                "eigen_floor": self._eigen_floor,
            }

        self._fit_svm(k_mat, y)

        self._trained = True
        self._training_time_s = time.monotonic() - start

        logger.info(
            "qsvm_trained",
            samples=len(x),
            features=len(x[0]) if x else 0,
            classes=len(self._classes),
            support_vectors=len(self._support_vectors),
            training_time_s=round(self._training_time_s, 3),
            conditioning=self._conditioning_diagnostics,
        )

    def _fit_svm(self, kernel_matrix: np.ndarray, y: list[int]) -> None:
        """Fit soft-margin SVMs (C=self._C) on the conditioned kernel, one-vs-rest.

        Only retains samples with non-zero dual coefficients as support
        vectors (pruning), reducing memory and inference cost.
        """
        labels = np.array(y)
        self._dual_coeffs = []
        self._intercepts = []
        if len(self._classes) < 2:
            self._support_vectors = list(self._train_X)
            self._support_labels = list(y)
            return

        positives = self._classes[1:] if len(self._classes) == 2 else self._classes
        all_support_mask = np.zeros(len(y), dtype=bool)

        for cls in positives:
            svm = SVC(C=self._C, kernel="precomputed").fit(kernel_matrix, labels == cls)
            row = np.zeros(len(y))
            row[svm.support_] = svm.dual_coef_[0]
            self._dual_coeffs.append(row.tolist())
            self._intercepts.append(float(svm.intercept_[0]))
            all_support_mask[svm.support_] = True

        # Prune: keep only samples that are support vectors in at least one SVM
        support_indices = np.where(all_support_mask)[0]
        self._support_vectors = [self._train_X[i] for i in support_indices]
        self._support_labels = [y[i] for i in support_indices]

        # Reindex dual coefficients to pruned support vectors
        if len(support_indices) > 0:
            coeffs_array = np.array(self._dual_coeffs)  # shape (n_svms, n_samples)
            pruned_coeffs = coeffs_array[:, support_indices]
            self._dual_coeffs = pruned_coeffs.tolist()
        else:
            self._dual_coeffs = [np.zeros(0).tolist() for _ in self._dual_coeffs]

    # ── Prediction ─────────────────────────────────────────────

    def _decision_scores(self, features: list[float]) -> dict[int, float]:
        if not self._dual_coeffs:
            return dict.fromkeys(self._classes, 0.0)

        coeffs = np.array(self._dual_coeffs)
        if coeffs.size == 0:
            return dict.fromkeys(self._classes, 0.0)

        # Evaluate kernel only against pruned support vectors
        k_row = np.zeros(coeffs.shape[1])
        for j in range(coeffs.shape[1]):
            k_row[j] = self._kernel.evaluate(features, self._support_vectors[j])

        decisions = (coeffs @ k_row + np.array(self._intercepts)).tolist()
        # Defensive: ensure decisions has at least one element
        if not decisions:
            decisions = [0.0]

        # Ensure we have at least 2 classes for binary classification
        # (fallback: assume binary classification with classes 0 and 1).
        classes = [0, 1] if len(self._classes) < 2 else self._classes

        if len(classes) == 2:
            return {classes[0]: -decisions[0], classes[1]: decisions[0]}
        return dict(zip(classes, decisions, strict=True))

    async def predict(self, features: list[float]) -> dict[str, Any]:
        if not self._trained:
            msg = f"QSVM model '{self._name}' is not trained; call train() before predict()."
            raise ModelNotTrainedError(msg)

        scores = self._decision_scores(features)
        if self._platt is not None and len(self._classes) == 2:
            # Calibrated: P(positive class) = sigmoid(a * margin + b), fitted on held-out rows.
            negative, positive = self._classes
            z = self._platt[0] * scores[positive] + self._platt[1]
            p_pos = 1.0 / (1.0 + float(np.exp(-z))) if z > -700 else 0.0
            probabilities = {str(negative): 1.0 - p_pos, str(positive): p_pos}
            best_class = positive if p_pos >= 0.5 else negative
        else:
            # Softmax of the SVM margins (not calibrated; Platt scaling recommended)
            scores_arr = np.array(list(scores.values()))
            exp = np.exp(scores_arr - np.max(scores_arr))
            probabilities = dict(zip(map(str, scores), (exp / exp.sum()).tolist(), strict=True))
            best_class = max(scores, key=scores.get)  # type: ignore[arg-type]
        confidence = probabilities[str(best_class)]

        return {
            "predicted_class": str(best_class),
            "confidence": round(confidence, 4),
            "probabilities": {k: round(v, 4) for k, v in probabilities.items()},
            "scores": {str(k): round(v, 4) for k, v in scores.items()},
            # One training class means nothing was learned to discriminate: the "confidence"
            # is a constant, not evidence. Flagged so consumers do not treat it as one.
            "degenerate": len(self._classes) < 2,
        }

    async def predict_quantum(self, features: list[float]) -> QuantumInferenceResult:
        result = await self.predict(features)
        predicted_class = result.get("predicted_class", "")
        confidence = result.get("confidence", 0.0)
        probabilities = result.get("probabilities", {})

        return QuantumInferenceResult(
            model_name=self._name,
            predictions={str(k): float(v) for k, v in probabilities.items()},
            predicted_class=predicted_class,
            confidence=float(confidence),
            risk_score=float(confidence) if predicted_class not in ("0", "unknown") else 0.0,
            metadata={
                "kernel": self._kernel.name,
                "feature_map": self._feature_map.name,
                "num_support_vectors": len(self._support_vectors),
                "num_classes": len(self._classes),
                "C": self._C,
                "conditioning": self._conditioning_diagnostics,
                "degenerate": bool(result.get("degenerate", False)),
                **self._provenance(),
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
                    rule_id="qsvm-detection",
                    rule_name="QSVM Threat Classification",
                    category=category,
                    severity=severity,
                    description=(
                        f"QSVM classified as threat class {class_idx} "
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
            metadata={"predicted_class": predicted, "num_classes": len(self._classes)},
        )

    # ── Persistence ─────────────────────────────────────────────

    def save(self) -> dict[str, Any]:
        return {
            "name": self._name,
            "version": self._version,
            "C": self._C,
            "kernel_ridge": self._kernel_ridge,
            "eigen_floor": self._eigen_floor,
            "psd_validation": self._psd_validation,
            "random_state": self._random_state,
            "trained": self._trained,
            "train_X": self._train_X,
            "train_y": self._train_y,
            "support_vectors": self._support_vectors,
            "support_labels": self._support_labels,
            "dual_coeffs": self._dual_coeffs,
            "intercepts": self._intercepts,
            "bias": self.bias,
            "classes": self._classes,
            "training_time_s": self._training_time_s,
            "kernel_time_s": self._kernel_time_s,
            "kernel_name": self._kernel.name,
            "feature_map_name": self._feature_map.name,
            "conditioning_diagnostics": self._conditioning_diagnostics,
            "platt": None if self._platt is None else list(self._platt),
        }

    def load(self, data: dict[str, Any]) -> None:
        self._name = data.get("name", self._name)
        self._version = data.get("version", self._version)
        self._C = data.get("C", self._C)
        self._kernel_ridge = data.get("kernel_ridge", self._kernel_ridge)
        self._eigen_floor = data.get("eigen_floor", self._eigen_floor)
        self._psd_validation = data.get("psd_validation", self._psd_validation)
        self._random_state = data.get("random_state", self._random_state)
        self._train_X = data.get("train_X", [])
        self._train_y = data.get("train_y", [])
        self._support_vectors = data.get("support_vectors", [])
        self._support_labels = data.get("support_labels", [])
        self._dual_coeffs = data.get("dual_coeffs", [])
        self._intercepts = data.get("intercepts", [])
        self._classes = data.get("classes", [])
        self._trained = data.get("trained", False)
        self._training_time_s = data.get("training_time_s", 0.0)
        self._kernel_time_s = data.get("kernel_time_s", 0.0)
        self._conditioning_diagnostics = data.get("conditioning_diagnostics", {})
        platt = data.get("platt")
        self._platt = (float(platt[0]), float(platt[1])) if platt else None

        if self._trained and not self._support_vectors:
            # Legacy state with trained=True but no support vectors: refit.
            self.train(self._train_X, self._train_y)

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["kernel"] = self._kernel.name
        base["feature_map"] = self._feature_map.name
        base["num_classes"] = len(self._classes)
        base["num_support_vectors"] = len(self._support_vectors)
        base["training_time_s"] = self._training_time_s
        base["kernel_time_s"] = self._kernel_time_s
        base["C"] = self._C
        base["conditioning"] = self._conditioning_diagnostics
        return base
