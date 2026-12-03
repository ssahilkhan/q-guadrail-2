"""Base classes and interfaces for dataset adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DatasetMetadata:
    """Metadata describing a dataset."""
    name: str
    version: str
    source_url: str
    license: str
    num_samples: int
    num_features: int
    num_classes: int
    class_names: list[str]
    feature_names: list[str]
    label_names: list[str]
    checksum: str
    # Optional extended metadata
    description: str = ""
    citation: str = ""
    year: int = 0
    num_samples_train: int = 0
    num_samples_test: int = 0
    feature_types: dict[str, str] = field(default_factory=dict)
    class_distribution: dict[int, int] = field(default_factory=dict)
    preprocessing_steps: list[str] = field(default_factory=list)


@dataclass
class DatasetSplit:
    """Train/test split container."""
    X_train: np.ndarray
    X_test: np.ndarray
    y_train: np.ndarray
    y_test: np.ndarray
    feature_names: list[str]
    class_names: list[str]
    metadata: dict = field(default_factory=dict)


class DatasetAdapter:
    """Abstract base class for dataset adapters.

    Provides a unified interface for loading, preprocessing, and splitting
    cybersecurity datasets.
    """

    NAME: str = "base"
    VERSION: str = "1.0"
    SOURCE_URL: str = ""
    LICENSE: str = ""
    EXPECTED_FILES: list[str] = []

    def __init__(self, config: Any = None):
        self.config = config
        self._cache: dict[str, any] = {}
        self._feature_names: list[str] = []
        self._class_names: list[str] = []

    @property
    def metadata(self) -> "DatasetMetadata":
        """Return dataset metadata."""
        raise NotImplementedError

    def validate_source(self, path: str | Path) -> bool:
        """Validate that source data exists and is valid."""
        raise NotImplementedError

    def load(self, force_reload: bool = False) -> tuple:
        """Load and preprocess dataset.

        Returns:
            Tuple of (X_train, X_test, y_train, y_test)
        """
        raise NotImplementedError

    def get_splits(self, test_size: float | None = None, random_state: int | None = None) -> tuple:
        """Get train/test splits."""
        raise NotImplementedError

    def get_feature_names(self) -> list[str]:
        """Get feature names after preprocessing."""
        if not self._feature_names:
            self.load()
        return self._feature_names

    def get_class_names(self) -> list[str]:
        if not self._class_names:
            self.load()
        return self._class_names

    def get_train_test_split(self) -> dict:
        """Get train/test split with metadata."""
        raise NotImplementedError

    def get_dataset_info(self) -> dict:
        """Get dataset information dictionary."""
        return {
            "name": self.__class__.NAME,
            "version": self.VERSION,
            "source_url": self.SOURCE_URL,
            "license": self.LICENSE,
            "num_samples": 0,
            "num_features": 0,
            "num_classes": 0,
            "class_distribution": {},
        }

    def get_dataset_info(self) -> dict:
        """Get dataset information."""
        return self.get_dataset_info()

    def _get_class_distribution(self) -> dict:
        return {}

    def save_processed(self, path: str | Path) -> None:
        """Save preprocessed dataset to disk."""
        raise NotImplementedError

    def load_processed(self, path: str | Path) -> tuple:
        """Load preprocessed dataset from disk."""
        raise NotImplementedError

    def get_dataset_info(self) -> dict:
        """Get dataset information."""
        return self.get_dataset_info()


class BinaryDatasetAdapterMixin:
    """Mixin for binary classification adapters."""

    @property
    def metadata(self):
        meta = super().metadata
        meta.num_classes = 2
        meta.class_names = ["Normal", "Attack"]
        return meta


class MultiClassDatasetAdapterMixin:
    """Mixin for multi-class classification adapters."""

    @property
    def metadata(self):
        meta = super().metadata
        meta.num_classes = len(self.get_class_names())
        meta.class_names = self.get_class_names()
        return meta
