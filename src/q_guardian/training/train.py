"""Training pipeline: fit the existing hybrid detector on prepared data.

Training reuses ``q_guardian.evaluation.HybridEvaluator`` — the framework's
real injection-detection model (normalizer -> feature extractor -> rule engine
-> isolation forest -> random forest -> optional quantum QSVM -> weighted-voting
fusion). No second training framework is introduced; this module only wires the
prepared train/validation pools into that evaluator and writes the run
artifacts:

* ``training_config.json`` — frozen pipeline configuration
* ``metrics.json`` — holdout/validation metrics from ``evaluate()``
* ``model/`` — ``HybridEvaluator`` joblib checkpoint
* ``training_log.txt`` — human-readable training log

``epochs`` / ``batch_size`` / ``learning_rate`` are accepted by the CLI for
interface parity but are recorded, not applied: the hybrid pipeline is
scikit-learn/quantum based, not a neural trainer.
"""

from __future__ import annotations

import inspect
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.evaluation.dataset import BenchmarkSample, PromptBenchmarkDataset
from q_guardian.evaluation.pipeline import DEFAULT_PROVIDER_WEIGHTS, HybridEvaluator
from q_guardian.ml.models.classifier import XGBoostThreatClassifier
from q_guardian.training.artifacts import label_distribution, write_json

if TYPE_CHECKING:
    from collections.abc import Callable

    from q_guardian.training.config import TrainingPipelineConfig
    from q_guardian.training.prepare import PreparedDatasets
    from q_guardian.training.schema import DatasetRecord

logger = structlog.get_logger("training.train")


@dataclass
class TrainingRun:
    """Result of a training run, with artifact locations."""

    config: TrainingPipelineConfig
    output_dir: Path
    train_samples: int
    validation_samples: int
    metrics: dict[str, Any]
    checkpoint_dir: Path
    training_log_path: Path
    elapsed_seconds: float
    resumed: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


class TrainingPipeline:
    """Fits ``HybridEvaluator`` on prepared training data.

    Args:
        evaluator_factory: Callable returning a ``HybridEvaluator``-like
            object (test seam; defaults to ``HybridEvaluator``).
    """

    def __init__(
        self,
        evaluator_factory: Callable[..., HybridEvaluator] | None = None,
    ) -> None:
        self._evaluator_factory = evaluator_factory or HybridEvaluator

    def train(
        self,
        config: TrainingPipelineConfig,
        prepared: PreparedDatasets,
        *,
        output_dir: str | Path | None = None,
        max_samples_per_class: int | None = None,
        resume: bool = False,
    ) -> TrainingRun:
        """Train the hybrid detector and persist run artifacts.

        Args:
            config: Pipeline configuration.
            prepared: Datasets prepared by ``DatasetPreparationPipeline``.
            output_dir: Run directory (defaults to ``prepared.output_dir``).
            max_samples_per_class: Optional override of the configured
                per-class training cap.
            resume: If True, reload the completed checkpoint in
                ``output_dir/model`` and re-run validation without fitting.
                This does not continue an interrupted fit: a checkpoint is
                only written after fitting finishes.

        Raises:
            ValueError: If there is no usable training data, or if ``resume=True``
                and the checkpoint was built with a different model configuration.
            FileNotFoundError: If ``resume=True`` and the checkpoint is missing
                or incomplete.
        """
        run_dir = Path(output_dir) if output_dir is not None else prepared.output_dir
        run_dir.mkdir(parents=True, exist_ok=True)

        checkpoint_dir = run_dir / "model"

        if resume:
            return self._resume_training(config, prepared, run_dir, checkpoint_dir)

        cap = (
            max_samples_per_class
            if max_samples_per_class is not None
            else config.max_samples_per_class
        )
        train_records = self._cap_train(config, prepared.train, cap)
        if not train_records:
            msg = "no training samples available"
            raise ValueError(msg)

        evaluator = self._evaluator_factory(**config.evaluator_kwargs())
        start = time.monotonic()
        evaluator.fit(
            [record.text for record in train_records],
            [record.label for record in train_records],
        )
        elapsed = round(time.monotonic() - start, 3)

        evaluator.save_state(checkpoint_dir)

        validation_metrics = self._validation_metrics(evaluator, config, prepared.validation)

        write_json(run_dir / "training_config.json", config.as_dict())
        metrics: dict[str, Any] = {
            "train_samples": len(train_records),
            "validation_samples": len(prepared.validation),
            "elapsed_seconds": elapsed,
            "validation": validation_metrics,
        }
        write_json(run_dir / "metrics.json", metrics)
        write_json(
            run_dir / "label_distribution.json",
            {name: label_distribution(records) for name, records in prepared.splits().items()},
        )

        log_path = self._write_log(
            run_dir,
            config,
            train_records,
            prepared.validation,
            validation_metrics,
            elapsed,
        )
        logger.info(
            "training_completed",
            train_samples=len(train_records),
            validation_samples=len(prepared.validation),
            elapsed_seconds=elapsed,
            checkpoint=str(checkpoint_dir),
        )
        return TrainingRun(
            config=config,
            output_dir=run_dir,
            train_samples=len(train_records),
            validation_samples=len(prepared.validation),
            metrics=metrics,
            checkpoint_dir=checkpoint_dir,
            training_log_path=log_path,
            elapsed_seconds=elapsed,
            resumed=False,
        )

    def _resume_training(
        self,
        config: TrainingPipelineConfig,
        prepared: PreparedDatasets,
        run_dir: Path,
        checkpoint_dir: Path,
    ) -> TrainingRun:
        """Resume from an existing checkpoint (load and validate only).

        Args:
            config: Pipeline configuration.
            prepared: Prepared datasets (used for validation).
            run_dir: Run directory containing artifacts.
            checkpoint_dir: Model checkpoint directory.

        Returns:
            TrainingRun with ``resumed=True`` and validation metrics from
            the loaded checkpoint.

        Raises:
            FileNotFoundError: If checkpoint directory or files missing.
            ValueError: If checkpoint is invalid or incompatible.
        """
        if not checkpoint_dir.exists():
            raise FileNotFoundError(
                f"Checkpoint directory not found: {checkpoint_dir}. "
                f"Run training without --resume first."
            )
        joblib_path = checkpoint_dir / "hybrid_evaluator.joblib"
        params_path = checkpoint_dir / "params.json"
        if not joblib_path.exists() or not params_path.exists():
            raise FileNotFoundError(
                f"Incomplete checkpoint in {checkpoint_dir}. "
                f"Expected hybrid_evaluator.joblib and params.json."
            )

        logger.info("resuming_from_checkpoint", checkpoint=str(checkpoint_dir))

        # Check compatibility first: never unpickle a checkpoint we will reject.
        self._validate_checkpoint_config(config, params_path)
        load_state = getattr(self._evaluator_factory, "load_state", HybridEvaluator.load_state)
        # F-21: resume unpickles a checkpoint, so require its sha256 sidecar and keep the
        # artifact inside this run directory.
        # Resuming is an explicit operator decision about this run directory: trust the
        # checkpoint's digest only when its sidecar proves the bytes are the ones we wrote.
        from q_guardian.security.artifact_integrity import (
            add_trusted_hash,
            sha256_file,
            sidecar_path,
        )

        sidecar = sidecar_path(joblib_path)
        actual_digest = sha256_file(joblib_path)
        if sidecar.is_file() and sidecar.read_text(encoding="ascii", errors="replace").split()[:1] == [
            actual_digest
        ]:
            add_trusted_hash(actual_digest)
        evaluator = load_state(checkpoint_dir, trusted_root=run_dir, require_integrity=True)

        # Run validation on the loaded model
        start = time.monotonic()
        validation_metrics = self._validation_metrics(evaluator, config, prepared.validation)
        elapsed = round(time.monotonic() - start, 3)

        # Update metrics.json with resume info
        metrics_path = run_dir / "metrics.json"
        if metrics_path.exists():
            with open(metrics_path, encoding="utf-8") as f:
                metrics = json.load(f)
        else:
            metrics = {}
        metrics.update(
            {
                "resumed": True,
                "resume_elapsed_seconds": elapsed,
                "validation": validation_metrics,
            }
        )
        write_json(metrics_path, metrics)

        # Append to training log
        log_path = self._append_resume_log(
            run_dir, prepared.validation, validation_metrics, elapsed
        )

        logger.info(
            "resume_completed",
            validation_samples=len(prepared.validation),
            elapsed_seconds=elapsed,
            checkpoint=str(checkpoint_dir),
        )
        return TrainingRun(
            config=config,
            output_dir=run_dir,
            # what the checkpoint was fitted on; 0 = not recorded
            train_samples=int(metrics.get("train_samples", 0)),
            validation_samples=len(prepared.validation),
            metrics=metrics,
            checkpoint_dir=checkpoint_dir,
            training_log_path=log_path,
            elapsed_seconds=elapsed,
            resumed=True,
        )

    @staticmethod
    def _validate_checkpoint_config(
        config: TrainingPipelineConfig,
        params_path: Path,
    ) -> None:
        """Reject a checkpoint built with a different model configuration.

        Compares the values ``HybridEvaluator`` would actually use, so a
        parameter absent from either side counts as its constructor default.
        """
        with open(params_path, encoding="utf-8") as f:
            saved_params = json.load(f)

        defaults: dict[str, Any] = {
            name: parameter.default
            for name, parameter in inspect.signature(HybridEvaluator).parameters.items()
        }
        defaults["provider_weights"] = dict(DEFAULT_PROVIDER_WEIGHTS)
        current = {**defaults, **config.evaluator_kwargs()}
        saved = {**defaults, **saved_params}
        mismatches = [
            f"{key}: current={current[key]}, saved={saved[key]}"
            for key in defaults
            if current[key] != saved[key]
        ]

        if mismatches:
            msg = "Checkpoint configuration mismatch:\n" + "\n".join(mismatches)
            raise ValueError(msg)

    @staticmethod
    def _append_resume_log(
        run_dir: Path,
        validation: list[DatasetRecord],
        validation_metrics: dict[str, Any],
        elapsed: float,
    ) -> Path:
        """Append resume information to the training log."""
        path = run_dir / "training_log.txt"
        lines = [
            "",
            "=" * 60,
            "RESUME FROM CHECKPOINT",
            "=" * 60,
            f"timestamp            : {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"validation samples   : {len(validation)}",
            f"resume elapsed       : {elapsed}s",
            "",
            "Validation metrics (resumed model):",
            json.dumps(validation_metrics, indent=2, ensure_ascii=False),
        ]
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path

    @staticmethod
    def _cap_train(
        config: TrainingPipelineConfig,
        records: list[DatasetRecord],
        cap: int | None,
    ) -> list[DatasetRecord]:
        if cap is None:
            return records
        by_label: dict[int, list[DatasetRecord]] = {}
        for record in records:
            by_label.setdefault(record.label, []).append(record)
        kept: list[DatasetRecord] = []
        for group in by_label.values():
            group = list(group)
            group.sort(key=lambda r: (r.text, r.source))
            kept.extend(group[:cap])
        return kept

    @staticmethod
    def _validation_metrics(
        evaluator: HybridEvaluator,
        config: TrainingPipelineConfig,
        validation: list[DatasetRecord],
    ) -> dict[str, Any]:
        if not validation:
            return {"note": "no validation split configured"}
        dataset = PromptBenchmarkDataset(
            [BenchmarkSample(r.text, r.label, r.category) for r in validation]
        )
        result = evaluator.evaluate(dataset, threshold=config.eval.threshold)
        return {provider: metrics for provider, metrics in result.items() if provider != "scores"}

    @staticmethod
    def _write_log(
        run_dir: Path,
        config: TrainingPipelineConfig,
        train_records: list[DatasetRecord],
        validation: list[DatasetRecord],
        validation_metrics: dict[str, Any],
        elapsed: float,
    ) -> Path:
        path = run_dir / "training_log.txt"
        lines = [
            "Q-Guardian training log",
            "=" * 60,
            f"timestamp            : {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"seed                 : {config.seed}",
            f"train sources        : {', '.join(config.datasets.train)}",
            f"validation sources   : {', '.join(config.datasets.validation)}",
            f"test sources         : {', '.join(config.datasets.test)}",
            f"external eval sources: {', '.join(config.datasets.external_eval)}",
            f"model                : quantum={config.model.quantum} "
            f"n_estimators={config.model.n_estimators} "
            f"contamination={config.model.contamination}",
            f"xgboost              : available={XGBoostThreatClassifier().is_available} "
            "(classical classifier provider; skipped only if the optional "
            "dependency is not installed)",
            f"train samples        : {len(train_records)}",
            f"validation samples   : {len(validation)}",
            f"elapsed              : {elapsed}s",
            "",
            "Validation metrics:",
            json.dumps(validation_metrics, indent=2, ensure_ascii=False),
            "",
            "NOTE: epochs/batch_size/learning_rate are recorded for CLI parity",
            "but the hybrid pipeline is scikit-learn/quantum based and does not",
            "apply them.",
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
