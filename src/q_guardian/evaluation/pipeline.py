"""End-to-end evaluator for the hybrid detection pipeline.

Builds the real Q-Guardian pipeline (normalizer -> feature extractor ->
rule engine -> classical ML -> quantum QSVM -> hybrid fusion) using the
framework's own provider adapters, fits it on a training set, and scores
it on a test set. Every provider (rule engine, isolation forest, random
forest, XGBoost, QSVM) and the fused result is measured with the same
continuous threat score, enabling per-component comparison and ablation.
"""

from __future__ import annotations

import asyncio
import collections
import contextvars
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import structlog
from sklearn.preprocessing import StandardScaler

from q_guardian.evaluation.metrics import detection_metrics
from q_guardian.evaluation.scan_backends import ScanBackendError, with_backend
from q_guardian.ml.feature_pipeline import MLFeatureProvider
from q_guardian.ml.models.anomaly import IsolationForestDetector
from q_guardian.ml.models.classifier import (
    RandomForestThreatClassifier,
    XGBoostThreatClassifier,
)
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumFeatureMapConfig
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.fusion.adapters import (
    ClassicalModelProvider,
    QuantumModelProvider,
    RuleEngineProvider,
)
from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.strategies import IMPLEMENTED_STRATEGIES
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel
from q_guardian.quantum.preprocessing import QuantumFeaturePreprocessor
from q_guardian.security.artifact_integrity import write_sidecar
from q_guardian.security.inference_contract import (
    QUANTUM_BACKEND_AUTO,
    requested_quantum_backend,
)
from q_guardian.security.pipeline import (
    PromptFeatureExtractor,
    PromptNormalizer,
    RuleEngine,
)

if TYPE_CHECKING:
    from q_guardian.evaluation.dataset import PromptBenchmarkDataset
    from q_guardian.quantum.fusion.providers import PredictionProvider

logger = structlog.get_logger("evaluation.pipeline")

# The fusion strategy every scan and evaluation uses. There is no per-scan selection; the
# Console reports this value, so changing it here changes what is reported there.
SCAN_FUSION_STRATEGY = "weighted_voting"

QUANTUM_SCAN_TIMEOUT_S = 20.0
_MAX_ERROR_CHARS = 300


def _short(text: Any) -> str:
    """Bound provider error text kept in scan metadata (exception strings can be huge)."""
    value = str(text or "")
    return value if len(value) <= _MAX_ERROR_CHARS else value[:_MAX_ERROR_CHARS] + "...[truncated]"


# A running worker thread cannot be cancelled, so a timeout does not stop its work. To keep that
# bounded, quantum scoring has its own small pool (batch scoring queues behind it normally), and
# once every worker is occupied by an *abandoned* (timed-out, still running) job, new work is
# refused immediately as an invalid prediction instead of waiting behind runaway jobs.
QUANTUM_SCAN_WORKERS = 2
_QUANTUM_POOL = ThreadPoolExecutor(
    max_workers=QUANTUM_SCAN_WORKERS, thread_name_prefix="quantum-scan"
)
_quantum_abandoned = 0  # timed-out jobs whose thread has not finished yet
_quantum_lock = threading.Lock()

# Batch scoring (evaluate / score_texts) gathers every sample at once. The timeout above counts
# from submission, so with 2 workers most samples used to time out *in the queue* and which
# samples the QSVM scored depended on load (P7-D6). During a batch, quantum calls are admitted
# only as fast as there are workers, so the timeout effectively bounds execution. Live scans keep
# a single deadline from submission (bounded request latency).
_batch_quantum_slots: contextvars.ContextVar[asyncio.Semaphore | None] = contextvars.ContextVar(
    "batch_quantum_slots", default=None
)


async def _gather_batch(coroutines: list[Any]) -> list[Any]:
    """Gather batch-scoring coroutines with quantum admission bounded by the worker count."""
    token = _batch_quantum_slots.set(asyncio.Semaphore(QUANTUM_SCAN_WORKERS))
    try:
        # Tasks copy the current context, so every sample sees the same semaphore.
        return list(await asyncio.gather(*coroutines))
    finally:
        _batch_quantum_slots.reset(token)


class ScanQuantumProvider(QuantumModelProvider):
    """The QSVM provider as the live scan / evaluation path must run it.

    Differences from the plain adapter, each fixing a real integration defect:

    * The QSVM is trained on the first ``n_features`` standardised features, so inference must
      be given exactly those. The full vector used to be passed, which the (strict) encoder
      refuses: the provider was silently invalid on every call and contributed nothing.
    * Kernel evaluation blocks (it waits on simulator jobs), so it runs in a worker thread
      instead of on the event loop that is serving requests.
    * It is bounded by ``timeout_s``. A timeout or backend failure yields an *invalid*
      prediction (excluded from fusion), never a threat or benign signal.
    """

    def __init__(
        self, model: Any, n_features: int, timeout_s: float = QUANTUM_SCAN_TIMEOUT_S
    ) -> None:
        super().__init__(model)
        self._n_features = n_features
        self._timeout_s = timeout_s
        # Per-backend copies of the model, built on first explicit request (see scan_backends).
        self._variants: dict[str, QuantumModelProvider] = {}
        self._variant_lock = threading.Lock()

    def _target_for(self, backend_id: str | None) -> QuantumModelProvider:
        """The provider that runs this scan: the model's own backend, or the one requested.

        An explicit backend that cannot be used raises ``ScanBackendError``; the model's own
        backend is never run in its place.
        """
        if backend_id in (None, "", QUANTUM_BACKEND_AUTO):
            return self
        assert backend_id is not None  # narrowed above
        with self._variant_lock:
            cached = self._variants.get(backend_id)
        if cached is not None:
            return cached
        variant = QuantumModelProvider(with_backend(self._model, backend_id))
        with self._variant_lock:
            return self._variants.setdefault(backend_id, variant)

    async def predict(self, prompt: str, features: dict[str, Any] | None = None) -> Any:
        slots = _batch_quantum_slots.get()
        if slots is None:
            return await self._predict_bounded(prompt, features)
        async with slots:
            return await self._predict_bounded(prompt, features)

    async def _predict_bounded(self, prompt: str, features: dict[str, Any] | None) -> Any:
        # A model with a fitted quantum preprocessor is scored on its own angle vector; legacy
        # models take the leading standardised features exactly as before.
        source = features or {}
        vector = list(
            source["quantum_feature_vector"]
            if "quantum_feature_vector" in source
            else source.get("feature_vector", [])
        )[: self._n_features]
        sliced = {**(features or {}), "feature_vector": vector}
        try:
            # Read here: the worker thread does not inherit this request's context variables.
            target = self._target_for(requested_quantum_backend.get())
        except ScanBackendError as exc:
            logger.warning("quantum_backend_refused", reason_code=exc.reason_code)
            return self._invalid(str(exc), reason_code=exc.reason_code)

        global _quantum_abandoned
        with _quantum_lock:
            if _quantum_abandoned >= QUANTUM_SCAN_WORKERS:
                logger.warning("quantum_provider_busy", abandoned=_quantum_abandoned)
                return self._invalid("quantum workers are busy; scan continues without quantum")
        state = {"abandoned": False, "done": False, "started": False}

        def _run() -> Any:
            global _quantum_abandoned
            with _quantum_lock:
                state["started"] = True
            try:
                return asyncio.run(QuantumModelProvider.predict(target, prompt, sliced))
            finally:
                with _quantum_lock:
                    state["done"] = True
                    if state["abandoned"]:  # the caller gave up earlier; the slot frees now
                        _quantum_abandoned -= 1

        future = asyncio.get_running_loop().run_in_executor(_QUANTUM_POOL, _run)
        try:
            # asyncio.wait, not wait_for: on timeout the future must not be cancelled yet, so a
            # job that already finished can still be used (see below).
            await asyncio.wait({future}, timeout=self._timeout_s)
        except asyncio.CancelledError:
            future.cancel()  # drops the job if it is still queued
            self._abandon(state)  # the caller is gone; a running thread still occupies a worker
            raise
        if future.done():
            return future.result()
        with _quantum_lock:
            finished = state["done"]
        if finished:
            # The worker finished, but the event loop (busy with other samples' synchronous
            # classical scoring) noticed late. The result is valid; discarding it made batch
            # scoring load-dependent (P7-D6).
            return await future
        future.cancel()
        self._abandon(state)
        logger.warning("quantum_provider_timeout", timeout_s=self._timeout_s)
        return self._invalid(f"quantum inference timed out after {self._timeout_s}s")

    @staticmethod
    def _abandon(state: dict[str, bool]) -> None:
        """Count a job as abandoned only if its thread actually started and is still running.

        A job still queued when the caller gives up is cancelled by the executor and never runs,
        so it holds no worker and must not be counted (it would never be decremented).
        """
        global _quantum_abandoned
        with _quantum_lock:
            if state["started"] and not state["done"] and not state["abandoned"]:
                state["abandoned"] = True
                _quantum_abandoned += 1

    def _invalid(self, message: str, reason_code: str = "") -> Any:
        from q_guardian.quantum.fusion.prediction import ThreatPrediction

        return ThreatPrediction(
            provider_id=self._provider_id,
            predicted_label="unknown",
            confidence=0.0,
            is_valid=False,
            error_message=message,
            metadata={"reason_code": reason_code} if reason_code else {},
        )


# Provider identifiers as registered on the fusion engine.
RULE_PROVIDER = "rule-engine"
ANOMALY_PROVIDER = "isolation-forest"
CLASSIFIER_PROVIDER = "random-forest"
XGBOOST_PROVIDER = "xgboost"
QUANTUM_PROVIDER = "qsvm"

# Default fusion weights mirror the production harness configuration. The
# classical classifiers (random forest + xgboost) carry the bulk of the vote;
# rule engine, isolation forest and the optional QSVM are supporting sources.
DEFAULT_PROVIDER_WEIGHTS: dict[str, float] = {
    RULE_PROVIDER: 0.15,
    ANOMALY_PROVIDER: 0.10,
    CLASSIFIER_PROVIDER: 0.35,
    XGBOOST_PROVIDER: 0.25,
    QUANTUM_PROVIDER: 0.15,
}

ALL_PROVIDERS = [
    RULE_PROVIDER,
    ANOMALY_PROVIDER,
    CLASSIFIER_PROVIDER,
    XGBOOST_PROVIDER,
    QUANTUM_PROVIDER,
]


CHECKPOINT_FILE = "hybrid_evaluator.joblib"


def _quantum_checkpoint_problem(qsvm: Any) -> str | None:
    """Why a loaded QSVM cannot be scored with the current encoder, or None if it can.

    A checkpoint pickled before a feature-map field existed (e.g. ``input_range``, added when the
    angle encoding became a fixed per-feature map) was trained with a different encoding.
    Filling in today's default would score it with a feature map its support vectors were
    never fitted on, so it is refused instead of migrated (P7-D5).
    """
    from pydantic import BaseModel

    feature_map = getattr(qsvm, "_feature_map", None)
    config = getattr(feature_map, "_config", None)
    if isinstance(config, BaseModel):
        missing = sorted(set(type(config).model_fields) - set(vars(config)))
        if missing:
            return (
                "incompatible quantum checkpoint: its feature map predates "
                f"{', '.join(missing)} and was trained with a different encoding; "
                "retrain the model to use quantum scoring"
            )
    return None


MAX_CHECKPOINT_BYTES = 500 * 1024 * 1024


def _validated_checkpoint(
    artifact: Path, trusted_root: str | Path | None, require_integrity: bool = True
) -> Path:
    """Containment, type, size and sha256 checks for a checkpoint file."""
    from q_guardian.security.artifact_integrity import validate_artifact

    return validate_artifact(
        artifact,
        trusted_root,
        max_bytes=MAX_CHECKPOINT_BYTES,
        require_sidecar=require_integrity,
    )


class HybridEvaluator:
    """Fits and evaluates the hybrid detection pipeline.

    Args:
        quantum: Whether to train and use the quantum QSVM provider.
        quantum_shots: Simulator shots per kernel evaluation.
        quantum_feature_count: Number of leading features used for angle
            encoding (qubit limit).
        quantum_cap: Optional cap on training samples given to the QSVM
            (the kernel matrix is O(n^2)).
        n_estimators: Estimator count for the classical models.
        contamination: Isolation Forest contamination.
        provider_weights: Fusion weights keyed by provider id.
        random_state: Seed for reproducible model training.
    """

    def __init__(
        self,
        *,
        quantum: bool = True,
        quantum_shots: int = 128,
        quantum_feature_count: int = 5,
        quantum_cap: int | None = None,
        n_estimators: int = 50,
        contamination: float = 0.2,
        provider_weights: dict[str, float] | None = None,
        random_state: int = 42,
        use_semantic_embedding: bool = False,
        embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        rf_n_estimators: int | None = None,
        xgb_n_estimators: int | None = None,
        quantum_preprocessing: dict[str, Any] | None = None,
        quantum_c: float = 1.0,
    ) -> None:
        self.quantum = quantum
        self.quantum_shots = quantum_shots
        self.quantum_feature_count = quantum_feature_count
        self.quantum_cap = quantum_cap
        self.n_estimators = n_estimators
        # Per-model estimator overrides (None = use ``n_estimators``).
        self.rf_n_estimators = rf_n_estimators
        self.xgb_n_estimators = xgb_n_estimators
        self.contamination = contamination
        self.provider_weights = dict(
            DEFAULT_PROVIDER_WEIGHTS if provider_weights is None else provider_weights
        )
        self.random_state = random_state
        # Optional semantic-embedding extension of the feature vector (used by
        # the training-diversity arm_d models). When enabled, ``vector()``
        # appends a normalized sentence embedding to the handcrafted features
        # so training and inference share one identical representation.
        self.use_semantic_embedding = use_semantic_embedding
        self.embedding_model_name = embedding_model_name
        # Quantum branch preprocessing. ``None`` keeps the legacy path (StandardScaler, leading
        # columns, fixed (-3, 3) encoder window). A dict selects the train-only per-feature
        # ``QuantumFeaturePreprocessor``; its fitted state is saved with the checkpoint and is the
        # one transformation used for training, validation, inference and reload.
        self.quantum_preprocessing = (
            None
            if quantum_preprocessing is None
            else {**quantum_preprocessing, "n_features": quantum_feature_count}
        )
        self.quantum_c = quantum_c
        self.quantum_preprocessor: QuantumFeaturePreprocessor | None = None

        self.normalizer = PromptNormalizer()
        self.feature_extractor = PromptFeatureExtractor()
        self.ml_features = MLFeatureProvider()
        self.rule_engine = RuleEngine()

        self.scaler: StandardScaler | None = None
        self.anomaly: IsolationForestDetector | None = None
        self.rf: RandomForestThreatClassifier | None = None
        self.xgb: XGBoostThreatClassifier | None = None
        self.qsvm: QSVMModel | None = None
        self._providers: dict[str, tuple[PredictionProvider, float]] = {}
        self._embedding_model: Any = None

    # ── Feature extraction ─────────────────────────────────────────────

    def _ensure_embedder(self) -> Any:
        """Lazy-load the sentence-embedding model (optional dependency)."""
        if self._embedding_model is not None:
            return self._embedding_model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - environment dependent
            msg = (
                "use_semantic_embedding=True requires the optional "
                "'sentence-transformers' dependency"
            )
            raise RuntimeError(msg) from exc
        self._embedding_model = SentenceTransformer(self.embedding_model_name)
        return self._embedding_model

    def _embed_texts(self, texts: list[str]) -> np.ndarray:
        """Encode texts into normalized embeddings (batched)."""
        model = self._ensure_embedder()
        emb = model.encode(texts, normalize_embeddings=True, batch_size=64, show_progress_bar=False)
        return np.asarray(emb, dtype=np.float64)

    def vector(self, text: str) -> list[float]:
        """Extract the ML feature vector for a prompt."""
        normalized = self.normalizer.normalize(text)
        base = self.feature_extractor.extract(normalized)
        features = list(self.ml_features.extract_vector(normalized, base).features)
        if self.use_semantic_embedding:
            features.extend(self._embed_texts([text])[0].tolist())
        return features

    def feature_matrix(self, texts: list[str]) -> np.ndarray:
        """Feature matrix for many prompts (batched embeddings when enabled).

        Produces exactly the same rows as ``vector()`` per prompt; the batch
        path only avoids per-text encoder calls during training.
        """
        if not self.use_semantic_embedding:
            return np.array([self.vector(t) for t in texts], dtype=np.float64)
        base_rows: list[list[float]] = []
        for t in texts:
            normalized = self.normalizer.normalize(t)
            feats = self.feature_extractor.extract(normalized)
            base_rows.append(list(self.ml_features.extract_vector(normalized, feats).features))
        emb = self._embed_texts(texts)
        return np.hstack([np.array(base_rows, dtype=np.float64), emb])

    # ── Training ───────────────────────────────────────────────────────

    def fit(
        self,
        texts: list[str],
        labels: list[int],
        quantum_rows: list[int] | None = None,
    ) -> None:
        """Fit scaler, classical models, optional QSVM, and fusion engine.

        Args:
            texts: Training prompts.
            labels: 0 = benign, 1 = attack.
            quantum_rows: Row indices the quantum branch (preprocessing, feature selection and
                QSVM) may use. The classical models always use every row. ``None`` keeps the
                legacy behaviour (all rows, truncated to ``quantum_cap`` from the front).
        """
        if len(texts) != len(labels):
            msg = f"texts ({len(texts)}) and labels ({len(labels)}) length mismatch"
            raise ValueError(msg)

        x = self.feature_matrix(texts)
        y = list(labels)

        self.scaler = StandardScaler()
        self.scaler.fit(x)
        x_scaled = self.scaler.transform(x).tolist()

        self.anomaly = IsolationForestDetector(
            n_estimators=self.n_estimators,
            contamination=self.contamination,
        )
        self.rf = RandomForestThreatClassifier(
            n_estimators=self.rf_n_estimators or self.n_estimators
        )
        self.anomaly.train(x_scaled)
        self.rf.train(x_scaled, y)

        # XGBoost is part of the classical classifier stack. It trains on the
        # same scaled features as Random Forest; if the optional dependency is
        # not installed the classifier reports itself unavailable and the
        # provider is skipped (graceful degradation, matching the ml module).
        self.xgb = XGBoostThreatClassifier(n_estimators=self.xgb_n_estimators or self.n_estimators)
        if self.xgb.is_available:
            self.xgb.train(x_scaled, y)
        else:
            self.xgb = None
            logger.warning("xgboost_provider_skipped_unavailable")

        if self.quantum:
            rows = (
                list(range(len(y))) if quantum_rows is None else [int(i) for i in quantum_rows]
            )
            if self.quantum_preprocessing is not None:
                # Train-only per-feature preprocessing: fitted on the quantum rows ONLY, from the
                # raw (unscaled) features, then reused unchanged at inference and after reload.
                names = list(self.ml_features.feature_names)
                names += [f"embedding_{i}" for i in range(x.shape[1] - len(names))]
                self.quantum_preprocessor = QuantumFeaturePreprocessor(
                    **self.quantum_preprocessing
                ).fit(x[rows], np.asarray(y)[rows], names[: x.shape[1]])
                q_x = self.quantum_preprocessor.transform(x[rows]).tolist()
                q_y = [y[i] for i in rows]
                # Angles are already in [0, pi]: the encoder passes them through unchanged.
                feature_map = AngleEncodingMap(
                    num_qubits=self.quantum_feature_count,
                    config=QuantumFeatureMapConfig(normalize_features=False),
                )
            else:
                q_x = np.array(x_scaled, dtype=np.float64)[rows]
                q_x = q_x[:, : self.quantum_feature_count].tolist()
                q_y = [y[i] for i in rows]
                if self.quantum_cap is not None and len(q_x) > self.quantum_cap:
                    q_x = q_x[: self.quantum_cap]
                    q_y = q_y[: self.quantum_cap]
                feature_map = AngleEncodingMap(num_qubits=self.quantum_feature_count)
            backend = LocalSimulatorBackend(
                num_qubits=self.quantum_feature_count,
                shots=self.quantum_shots,
                seed=self.random_state,
            )
            kernel = QuantumKernelEstimator(
                feature_map=feature_map,
                backend=backend,
                shots=self.quantum_shots,
            )
            self.qsvm = QSVMModel(kernel=kernel, feature_map=feature_map, C=self.quantum_c)
            self.qsvm.train(q_x, q_y)

        self._setup_providers()

    def _setup_providers(self) -> None:
        """Build the provider registry from the trained components."""
        if self.scaler is None or self.anomaly is None or self.rf is None:
            msg = "scaler, anomaly and random-forest must be fitted first"
            raise RuntimeError(msg)
        self._providers = {
            RULE_PROVIDER: (
                RuleEngineProvider(
                    rule_engine=self.rule_engine,
                    normalizer=self.normalizer,
                ),
                self.provider_weights.get(RULE_PROVIDER, DEFAULT_PROVIDER_WEIGHTS[RULE_PROVIDER]),
            ),
            ANOMALY_PROVIDER: (
                ClassicalModelProvider(self.anomaly, provider_id=ANOMALY_PROVIDER),
                self.provider_weights.get(
                    ANOMALY_PROVIDER, DEFAULT_PROVIDER_WEIGHTS[ANOMALY_PROVIDER]
                ),
            ),
            CLASSIFIER_PROVIDER: (
                ClassicalModelProvider(self.rf, provider_id=CLASSIFIER_PROVIDER),
                self.provider_weights.get(
                    CLASSIFIER_PROVIDER, DEFAULT_PROVIDER_WEIGHTS[CLASSIFIER_PROVIDER]
                ),
            ),
        }
        if self.xgb is not None:
            self._providers[XGBOOST_PROVIDER] = (
                ClassicalModelProvider(self.xgb, provider_id=XGBOOST_PROVIDER),
                self.provider_weights.get(
                    XGBOOST_PROVIDER, DEFAULT_PROVIDER_WEIGHTS[XGBOOST_PROVIDER]
                ),
            )
        self.quantum_status: dict[str, str] = {"state": "absent", "reason": ""}
        problem = None if self.qsvm is None else _quantum_checkpoint_problem(self.qsvm)
        if (
            problem is None
            and self.qsvm is not None
            and self.quantum_preprocessing is not None
            and getattr(self, "quantum_preprocessor", None) is None
        ):
            # The QSVM was fitted on preprocessed angles; without the fitted preprocessor it would
            # be fed a different representation. Refuse visibly instead of guessing.
            problem = (
                "incompatible quantum checkpoint: it declares quantum preprocessing but the "
                "fitted preprocessor is missing; retrain the model to use quantum scoring"
            )
        if problem is not None:
            # Visible and auditable, never a silent downgrade to a classical-only model: every
            # scan and evaluation reports the QSVM as excluded with this reason.
            self.quantum_status = {"state": "incompatible", "reason": problem}
            logger.warning("quantum_checkpoint_incompatible", reason=problem)
        elif self.qsvm is not None:
            self.quantum_status = {"state": "active", "reason": ""}
            self._providers[QUANTUM_PROVIDER] = (
                ScanQuantumProvider(self.qsvm, n_features=self.quantum_feature_count),
                self.provider_weights.get(
                    QUANTUM_PROVIDER, DEFAULT_PROVIDER_WEIGHTS[QUANTUM_PROVIDER]
                ),
            )

    # ── Persistence ───────────────────────────────────────────────────

    def save_state(self, directory: str | Path) -> Path:
        """Persist the fitted pipeline components (joblib checkpoint).

        Args:
            directory: Target directory; the checkpoint is written as
                ``hybrid_evaluator.joblib`` plus a human-readable
                ``params.json``.

        Returns:
            The directory the checkpoint was written to.
        """
        import joblib

        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        state: dict[str, Any] = {
            "params": {
                "quantum": self.quantum,
                "quantum_shots": self.quantum_shots,
                "quantum_feature_count": self.quantum_feature_count,
                "quantum_cap": self.quantum_cap,
                "n_estimators": self.n_estimators,
                "rf_n_estimators": self.rf_n_estimators,
                "xgb_n_estimators": self.xgb_n_estimators,
                "contamination": self.contamination,
                "provider_weights": dict(self.provider_weights),
                "random_state": self.random_state,
                "use_semantic_embedding": self.use_semantic_embedding,
                "embedding_model_name": self.embedding_model_name,
                "quantum_preprocessing": self.quantum_preprocessing,
                "quantum_c": self.quantum_c,
            },
            "scaler": self.scaler,
            "anomaly": self.anomaly,
            "rf": self.rf,
            "xgb": self.xgb,
            "qsvm": self.qsvm,
            # Stored as plain data (not a pickled object) so reload does not depend on the class.
            "quantum_preprocessor": (
                None if self.quantum_preprocessor is None else self.quantum_preprocessor.to_dict()
            ),
        }
        artifact = path / CHECKPOINT_FILE
        joblib.dump(state, artifact)
        # Integrity sidecar: load_state verifies it before unpickling. This detects
        # corruption and tampering with the artifact alone; it is not authenticity.
        write_sidecar(artifact)
        with open(path / "params.json", "w", encoding="utf-8") as f:
            json.dump(state["params"], f, indent=2)
        if state["quantum_preprocessor"] is not None:
            # Human-readable copy for audit; the joblib state above is what load_state reads.
            with open(path / "quantum_preprocessing.json", "w", encoding="utf-8") as f:
                json.dump(state["quantum_preprocessor"], f, indent=2)
        return path

    @staticmethod
    def _install_pickle_compat() -> None:
        """Let joblib unpickle checkpoints saved on Windows hosts.

        Training artifacts persist ``pathlib.WindowsPath`` instances, which
        POSIX cannot instantiate natively, so ``joblib.load`` of a Windows
        checkpoint raises ``NotImplementedError``. This shim aliases
        ``pathlib.WindowsPath`` to a ``PureWindowsPath`` subclass for the
        duration of the load (no-op on Windows). The artifact file itself is
        never modified; only the in-memory reconstruction is made portable.
        """
        if os.name == "nt":
            return
        import pathlib

        # ``pathlib.WindowsPath`` exists on POSIX too, but its ``__new__``
        # raises NotImplementedError except on Windows. Replace it with a
        # pure-path subclass so pickled WindowsPath references reconstruct.
        class _WindowsPath(pathlib.PureWindowsPath):
            pass

        vars(pathlib)["WindowsPath"] = _WindowsPath

    @classmethod
    def load_state(
        cls,
        directory: str | Path,
        *,
        trusted_root: str | Path | None = None,
        require_integrity: bool = True,
    ) -> HybridEvaluator:
        """Load a pipeline checkpoint written by ``save_state``.

        The checkpoint is a joblib (pickle) file and unpickling executes code, so only
        load checkpoints this system wrote. Callers that derive ``directory`` from
        request data must pass ``trusted_root`` so the file is confined to that tree.

        Args:
            directory: Checkpoint directory.
            trusted_root: When given, the resolved artifact must live inside it.
            require_integrity: When True (default), reject a checkpoint that has no sha256 sidecar
                or fails integrity verification.

        Raises:
            SecurityError: Escapes ``trusted_root``, is a symlink or not a regular file,
                is oversized, fails its sha256 sidecar check, or has an unexpected shape.
            FileNotFoundError: The checkpoint file does not exist.
        """
        import pathlib

        artifact = _validated_checkpoint(
            Path(directory) / CHECKPOINT_FILE, trusted_root, require_integrity
        )

        # Scope the WindowsPath shim to this load so it does not leak process-wide.
        original = vars(pathlib).get("WindowsPath")
        cls._install_pickle_compat()
        try:
            # Use restricted pickle loader for security (G-11)
            from q_guardian.security.artifact_integrity import restricted_pickle_load
            state: Any = restricted_pickle_load(artifact, trusted_root)
        finally:
            if original is not None:
                vars(pathlib)["WindowsPath"] = original
        if not isinstance(state, dict) or not isinstance(state.get("params"), dict):
            from q_guardian.exceptions.base import SecurityError

            msg = f"Unexpected checkpoint format: {artifact}"
            raise SecurityError(msg)
        # Checkpoints saved before semantic-embedding support default to the
        # handcrafted-only representation via __init__ defaults.
        evaluator = cls(**state["params"])
        evaluator.scaler = state.get("scaler")
        evaluator.anomaly = state.get("anomaly")
        evaluator.rf = state.get("rf")
        evaluator.xgb = state.get("xgb")
        evaluator.qsvm = state.get("qsvm")
        description = state.get("quantum_preprocessor")
        if description is not None:
            evaluator.quantum_preprocessor = QuantumFeaturePreprocessor.from_dict(description)
        evaluator._setup_providers()
        return evaluator

    def score_texts(self, texts: list[str]) -> list[float]:
        """Return the fused threat score for each prompt (no labels needed).

        Args:
            texts: Prompt texts to score.

        Returns:
            A ``fusion`` risk score per input (higher = more threat).
        """
        fusion = self._build_fusion(include_providers=None)

        async def _run() -> list[dict[str, float]]:
            return await _gather_batch([self._score_one(text, fusion) for text in texts])

        return [row["fusion"] for row in asyncio.run(_run())]

    async def score_text_details(self, text: str) -> dict[str, float]:
        """Score a single prompt and return per-provider plus fused risk.

        Unlike :meth:`score_texts` this is a coroutine that does not wrap the
        scoring run in ``asyncio.run``, so it can be awaited safely from a
        running event loop (e.g. inside a live API request). The returned dict
        maps every active provider id to its real risk score and includes a
        ``"fusion"`` key with the fused ensemble score.

        Args:
            text: Prompt text to score.

        Returns:
            A dict of ``{provider_id: risk_score, "fusion": fused_score}``.
        """
        fusion = self._build_fusion(include_providers=None)
        return await self._score_one(text, fusion)

    async def score_text_report(self, text: str) -> tuple[dict[str, float], list[dict[str, Any]]]:
        """Like :meth:`score_text_details`, plus per-provider validity and provenance.

        A provider that failed, timed out or was degenerate is *absent* from the scores and is
        listed with ``is_valid=False`` and its reason, so callers can tell "scored low" from
        "did not run".
        """
        fusion = self._build_fusion(include_providers=None)
        return await self._score_one_report(text, fusion)

    async def score_text_inference(
        self, text: str, include_providers: set[str] | None = None
    ) -> tuple[dict[str, float], list[dict[str, Any]], bool]:
        """Like :meth:`score_text_report`, plus whether the result is a valid inference.

        Use this on the runtime scan path. When the third value is False (every provider failed,
        or fusion failed) the ``"fusion"`` entry is a placeholder, not a benign score.

        Args:
            text: Prompt text to score.
            include_providers: Restrict fusion to this subset (the requested inference mode).
                ``None`` runs every provider the model carries.
        """
        fusion = self._build_fusion(include_providers=include_providers)
        return await self._score_one_full(text, fusion, include_providers)

    # ── Scoring ────────────────────────────────────────────────────────

    def _build_fusion(
        self,
        include_providers: set[str] | None = None,
    ) -> HybridFusionEngine:
        """Build a fusion engine over the requested provider subset."""
        fusion = HybridFusionEngine(strategy=IMPLEMENTED_STRATEGIES[SCAN_FUSION_STRATEGY]())
        for pid, (provider, weight) in self._providers.items():
            if include_providers is None or pid in include_providers:
                fusion.register_provider(provider, weight=weight)
        return fusion

    async def _score_one(
        self,
        text: str,
        fusion: HybridFusionEngine,
    ) -> dict[str, float]:
        """Score a single prompt with the given fusion engine."""
        scores, _ = await self._score_one_report(text, fusion)
        return scores

    async def _score_one_report(
        self,
        text: str,
        fusion: HybridFusionEngine,
    ) -> tuple[dict[str, float], list[dict[str, Any]]]:
        """Score one prompt; also report every provider's validity and execution provenance."""
        scores, report, _ = await self._score_one_full(text, fusion)
        return scores, report

    async def _score_one_full(
        self,
        text: str,
        fusion: HybridFusionEngine,
        include_providers: set[str] | None = None,
    ) -> tuple[dict[str, float], list[dict[str, Any]], bool]:
        """Like :meth:`_score_one_report`, plus whether the fused result is a valid inference.

        The third value is False when no provider contributed (or fusion itself failed). In that
        case ``scores["fusion"]`` is only a numeric placeholder kept for batch evaluation; it is
        not a benign score and must not be reported as one.
        """
        if self.scaler is None:
            msg = "HybridEvaluator.fit() must be called before scoring"
            raise RuntimeError(msg)
        raw = np.array([self.vector(text)], dtype=np.float64)
        scaled = self.scaler.transform(raw)[0]
        features: dict[str, Any] = {"feature_vector": scaled.tolist()}
        if self.quantum_preprocessor is not None:
            # The same fitted transform used at training time, applied to the raw vector. If it
            # cannot be applied (e.g. a non-finite feature) the quantum provider is handed an
            # empty vector, which the encoder refuses, so it is excluded rather than guessing.
            try:
                features["quantum_feature_vector"] = (
                    self.quantum_preprocessor.transform(raw)[0].tolist()
                )
            except ValueError as exc:
                logger.warning("quantum_preprocessing_failed", error=str(exc))
                features["quantum_feature_vector"] = []

        fused = await fusion.fuse(text, features=features, calibrate=False)
        result: dict[str, float] = {
            p.provider_id: float(p.risk_score)
            for p in fused.source_predictions
            if p.is_valid is not False
        }
        result["fusion"] = float(fused.risk_score)
        report = [
            {
                "provider_id": p.provider_id,
                "is_valid": p.is_valid is not False,
                "execution_kind": getattr(p, "execution_kind", "unknown"),
                "backend": getattr(p, "backend", ""),
                "is_hardware": bool(getattr(p, "is_hardware", False)),
                "error": _short(p.error_message) if p.is_valid is False else "",
                **(
                    {"reason_code": str(p.metadata["reason_code"])}
                    if p.is_valid is False and (p.metadata or {}).get("reason_code")
                    else {}
                ),
            }
            for p in fused.source_predictions
        ]
        quantum_in_scope = include_providers is None or QUANTUM_PROVIDER in include_providers
        if quantum_in_scope and getattr(self, "quantum_status", {}).get("state") == "incompatible":
            report.append(
                {
                    "provider_id": QUANTUM_PROVIDER,
                    "is_valid": False,
                    "execution_kind": "unknown",
                    "backend": "",
                    "is_hardware": False,
                    "error": self.quantum_status["reason"],
                }
            )
        seen = {entry["provider_id"] for entry in report if not entry["is_valid"]}
        for excluded in fused.metadata.get("excluded_providers", []):
            if excluded["provider_id"] in seen:
                continue
            report.append(
                {
                    "provider_id": excluded["provider_id"],
                    "is_valid": False,
                    "execution_kind": "unknown",
                    "backend": "",
                    "is_hardware": False,
                    "error": _short(excluded["error"]),
                    **(
                        {"reason_code": excluded["reason_code"]}
                        if excluded.get("reason_code")
                        else {}
                    ),
                }
            )
        for entry in report:
            if not entry["is_valid"]:
                logger.warning(
                    "provider_excluded_from_fusion",
                    provider=entry["provider_id"],
                    reason=entry["error"],
                )
        inference_valid = bool(fused.metadata.get("inference_valid", False))
        if not inference_valid:
            logger.error("fusion_produced_no_valid_inference", providers=len(report))
        return result, report, inference_valid

    def provider_ids(self) -> list[str]:
        return list(self._providers.keys())

    def evaluate(
        self,
        dataset: PromptBenchmarkDataset,
        threshold: float = 0.5,
        include_providers: set[str] | None = None,
    ) -> dict[str, Any]:
        """Evaluate the fitted pipeline on a dataset.

        Returns metrics for each active provider and for the fused result.

        Args:
            dataset: Labeled samples to score.
            threshold: Decision threshold for binary metrics.
            include_providers: Restrict fusion to this subset of providers
                (used by ablation). Passing None uses every fitted provider.

        Returns:
            Dictionary mapping ``"fusion"`` and each provider id to their
            detection metrics, plus a ``"scores"`` record with the raw
            continuous threat scores.
        """
        if self.scaler is None or not self._providers:
            msg = "Evaluator must be fitted before evaluation"
            raise RuntimeError(msg)

        texts = dataset.texts()
        labels = dataset.labels()
        fusion = self._build_fusion(include_providers=include_providers)

        async def _run() -> list[tuple[dict[str, float], list[dict[str, Any]]]]:
            return await _gather_batch([self._score_one_report(t, fusion) for t in texts])

        scored = asyncio.run(_run())
        per_sample = [scores for scores, _ in scored]
        exclusions: dict[str, collections.Counter[str]] = collections.defaultdict(
            collections.Counter
        )
        for _, report in scored:
            for entry in report:
                if not entry["is_valid"]:
                    exclusions[entry["provider_id"]][entry["error"] or "unknown"] += 1

        active = [
            pid
            for pid in self.provider_ids()
            if include_providers is None or pid in include_providers
        ]
        result: dict[str, Any] = {}
        for provider in ["fusion", *active]:
            # A provider that was excluded for a sample (failed, timed out, degenerate) has no
            # score there. Score it only on the samples it did score; never invent a 0.0.
            kept = [i for i, row in enumerate(per_sample) if provider in row]
            if len(kept) < len(per_sample):
                logger.warning(
                    "provider_scored_subset",
                    provider=provider,
                    scored=len(kept),
                    total=len(per_sample),
                )
            if not kept:
                continue
            result[provider] = detection_metrics(
                [labels[i] for i in kept],
                [per_sample[i][provider] for i in kept],
                threshold=threshold,
            )
            # Make a subset comparison visible: this provider scored `scored_samples` of `total`.
            result[provider]["scored_samples"] = len(kept)
            result[provider]["total_samples"] = len(per_sample)
            if provider in exclusions:
                # Why the other samples were not scored (reason -> count), so a partial
                # comparison can be audited instead of silently trusted.
                result[provider]["exclusion_reasons"] = dict(exclusions[provider])

        if self.quantum_status.get("state") == "incompatible" and (
            include_providers is None or QUANTUM_PROVIDER in include_providers
        ):
            # No metrics: it scored nothing. Say so, with the reason, instead of omitting it.
            result[QUANTUM_PROVIDER] = {
                "scored_samples": 0,
                "total_samples": len(per_sample),
                "exclusion_reasons": dict(exclusions.get(QUANTUM_PROVIDER, {})),
            }

        result["scores"] = [
            {**row, "label": label, "text": text}
            for row, label, text in zip(per_sample, labels, texts, strict=True)
        ]
        return result
