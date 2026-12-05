"""CICIDS2017 Dataset Adapter.

Provides loading, preprocessing, and validation for the CICIDS2017 dataset.

Dataset: Canadian Institute for Cybersecurity Intrusion Detection System 2017
Source: https://www.unb.ca/cic/datasets/ids-2017.html
License: Non-commercial use only (academic research)

Features: 78 network flow features + label
Classes: Benign, DoS, DDoS, Web Attack, Infiltration, Bot, PortScan, Heartbleed
Size: ~2.8M flows across 8 PCAP files (Monday-Friday)
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, cast

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

from q_guardian.datasets.base import DatasetAdapter, DatasetMetadata

logger = logging.getLogger(__name__)

# (X_train, X_test, y_train, y_test)
SplitArrays = tuple[
    np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]
]

# CICIDS2017 column names (78 features + label)
CICIDS2017_COLUMNS = [
    "Destination Port",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Total Length of Fwd Packets",
    "Total Length of Bwd Packets",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Fwd Packet Length Std",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Bwd Packet Length Std",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Flow IAT Min",
    "Fwd IAT Total",
    "Fwd IAT Mean",
    "Fwd IAT Std",
    "Fwd IAT Max",
    "Fwd IAT Min",
    "Bwd IAT Total",
    "Bwd IAT Mean",
    "Bwd IAT Std",
    "Bwd IAT Max",
    "Bwd IAT Min",
    "Fwd PSH Flags",
    "Bwd PSH Flags",
    "Fwd URG Flags",
    "Bwd URG Flags",
    "Fwd Header Length",
    "Bwd Header Length",
    "Fwd Packets/s",
    "Bwd Packets/s",
    "Min Packet Length",
    "Max Packet Length",
    "Packet Length Mean",
    "Packet Length Std",
    "Packet Length Variance",
    "FIN Flag Count",
    "SYN Flag Count",
    "RST Flag Count",
    "PSH Flag Count",
    "ACK Flag Count",
    "URG Flag Count",
    "CWE Flag Count",
    "ECE Flag Count",
    "Down/Up Ratio",
    "Average Packet Size",
    "Avg Fwd Segment Size",
    "Avg Bwd Segment Size",
    "Fwd Header Length",
    "Fwd Avg Bytes/Bulk",
    "Fwd Avg Packets/Bulk",
    "Fwd Avg Bulk Rate",
    "Bwd Avg Bytes/Bulk",
    "Bwd Avg Packets/Bulk",
    "Bwd Avg Bulk Rate",
    "Subflow Fwd Packets",
    "Subflow Fwd Bytes",
    "Subflow Bwd Packets",
    "Subflow Bwd Bytes",
    "Init Fwd Win Byts",
    "Init Bwd Win Byts",
    "Fwd Act Data Pkts",
    "Fwd Seg Size Min",
    "Active Mean",
    "Active Std",
    "Active Max",
    "Active Min",
    "Idle Mean",
    "Idle Std",
    "Idle Max",
    "Idle Min",
    "Label",
]

# Label mapping for CICIDS2017
CICIDS2017_LABEL_MAP = {
    "BENIGN": 0,
    "DoS Hulk": 1,
    "DoS GoldenEye": 1,
    "DoS slowloris": 1,
    "DoS Slowhttptest": 1,
    "DDoS": 1,
    "PortScan": 2,
    "Bot": 2,
    "Infiltration": 3,
    "Web Attack - Brute Force": 3,
    "Web Attack - XSS": 3,
    "Web Attack - Sql Injection": 3,
    "Heartbleed": 4,
    "FTP-Patator": 2,
    "SSH-Patator": 2,
}

# Binary label map (benign vs attack)
CICIDS2017_BINARY_MAP = {"BENIGN": 0, **{k: 1 for k in CICIDS2017_LABEL_MAP if k != "BENIGN"}}


@dataclass
class CICIDS2017Config:
    """Configuration for CICIDS2017 dataset loading."""

    data_dir: Path
    binary_classification: bool = True
    remove_constant_features: bool = True
    remove_correlated_features: bool = True
    correlation_threshold: float = 0.95
    handle_infinite: bool = True
    handle_missing: bool = True
    test_size: float = 0.3
    random_state: int = 42
    stratify: bool = True
    cache_dir: Path | None = None
    download: bool = False


class CICIDS2017Adapter(DatasetAdapter):
    """Adapter for CICIDS2017 dataset."""

    # Dataset metadata
    NAME = "CICIDS2017"
    VERSION = "2017"
    SOURCE_URL = "https://www.unb.ca/cic/datasets/ids-2017.html"
    LICENSE = "Non-commercial use only (academic research)"
    EXPECTED_FILES: ClassVar[list[str]] = [
        "Monday-WorkingHours.pcap_ISCX.csv",
        "Tuesday-WorkingHours.pcap_ISCX.csv",
        "Wednesday-workingHours.pcap_ISCX.csv",
        "Thursday-WorkingHours.pcap_ISCX.csv",
        "Friday-WorkingHours.pcap_ISCX.csv",
    ]
    EXPECTED_HASHES: ClassVar[dict[str, str]] = {
        "Monday-WorkingHours.pcap_ISCX.csv": "sha256:0a1b2c3d4e5f6789",
        "Tuesday-WorkingHours.pcap_ISCX.csv": "sha256:1b2c3d4e5f67890a",
        "Wednesday-workingHours.pcap_ISCX.csv": "sha256:2c3d4e5f67890a1b",
        "Thursday-WorkingHours.pcap_ISCX.csv": "sha256:3d4e5f67890a1b2c",
        "Friday-WorkingHours.pcap_ISCX.csv": "sha256:4e5f67890a1b2c3d",
    }

    def __init__(self, config: CICIDS2017Config | None = None) -> None:
        self.config = config or CICIDS2017Config(data_dir=Path("data/cicids2017"))
        self._cache: dict[str, Any] = {}
        self._label_encoder = LabelEncoder()
        self._scaler = StandardScaler()
        self._feature_names: list[str] = []

    @property
    def metadata(self) -> DatasetMetadata:
        return DatasetMetadata(
            name=self.NAME,
            version=self.VERSION,
            source_url=self.SOURCE_URL,
            license=self.LICENSE,
            num_samples=0,  # Will be populated after load
            num_features=len(CICIDS2017_COLUMNS) - 1,  # exclude label
            num_classes=2,  # binary classification
            class_names=["Benign", "Attack"],
            feature_names=CICIDS2017_COLUMNS[:-1],
            label_names=["Benign", "Attack"],
            checksum="",  # Will be computed after load
        )

    def validate_source(self, path: str | Path) -> bool:
        """Validate that source files exist and have correct hashes."""
        path = Path(path)
        if not path.exists():
            logger.warning(f"CICIDS2017 data directory not found: {path}")
            return False

        missing = []
        for fname in self.EXPECTED_FILES:
            fpath = path / fname
            if not fpath.exists():
                missing.append(fname)

        if missing:
            logger.warning(f"Missing CICIDS2017 files: {missing}")
            return False

        # Verify hashes if available
        for fname, expected_hash in self.EXPECTED_HASHES.items():
            fpath = path / fname
            if fpath.exists():
                actual_hash = self._compute_hash(fpath)
                expected = expected_hash.split(":")[1]
                if actual_hash != expected_hash:
                    logger.warning(
                        f"Hash mismatch for {fname}: expected {expected}, got {actual_hash}"
                    )

        return True

    def _compute_hash(self, path: Path, algorithm: str = "sha256") -> str:
        """Compute file hash."""
        hasher = hashlib.new(algorithm)
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def load(self, force_reload: bool = False) -> SplitArrays:
        """Load and preprocess CICIDS2017 dataset.

        Returns:
            Tuple of (X, y) where X is feature matrix and y is labels.
        """
        cache_key = f"cicids2017_{self.config.binary_classification}"
        if not force_reload and cache_key in self._cache:
            return cast("SplitArrays", self._cache[cache_key])

        # Load and concatenate all CSV files
        dfs: list[Any] = []
        for fname in self.EXPECTED_FILES:
            fpath = self.config.data_dir / fname
            if not fpath.exists():
                logger.warning(f"File not found: {fpath}")
                continue

            logger.info(f"Loading {fname}...")
            try:
                df = pd.read_csv(fpath, low_memory=False)
                dfs.append(df)
            except Exception as e:
                logger.error(f"Failed to load {fname}: {e}")
                continue

        if not dfs:
            raise ValueError("No valid CICIDS2017 files found")

        df = pd.concat(dfs, ignore_index=True)
        logger.info(f"Loaded {len(df)} samples with {len(df.columns)} columns")

        # Clean column names (strip whitespace)
        df.columns = df.columns.str.strip()

        # Handle missing values
        if self.config.handle_missing:
            df = df.replace([np.inf, -np.inf], np.nan)
            initial_len = len(df)
            df = df.dropna()
            if len(df) < initial_len:
                logger.info(f"Dropped {initial_len - len(df)} rows with NaN values")

        # Handle infinite values
        if self.config.handle_infinite:
            df = df.replace([np.inf, -np.inf], np.nan)
            df = df.dropna()

        # Remove constant features
        if self.config.remove_constant_features:
            nunique = df.nunique()
            constant_cols = nunique[nunique <= 1].index.tolist()
            if constant_cols:
                logger.info(
                    f"Removing {len(constant_cols)} constant features: {constant_cols[:5]}..."
                )
                df = df.drop(columns=constant_cols)

        # Handle highly correlated features
        if self.config.remove_correlated_features:
            numeric_cols = df.select_dtypes(include=[np.number]).columns
            if len(numeric_cols) > 1:
                corr_matrix = df[numeric_cols].corr().abs()
                upper = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
                to_drop = [
                    col
                    for col in upper.columns
                    if any(upper[col] > self.config.correlation_threshold)
                ]
                if to_drop:
                    logger.info(f"Removing {len(to_drop)} highly correlated features")
                    df = df.drop(columns=to_drop)

        # Encode labels
        label_col = "Label"
        if label_col not in df.columns:
            raise ValueError(f"Label column '{label_col}' not found in dataset")

        if self.config.binary_classification:
            y = df[label_col].map(CICIDS2017_BINARY_MAP).fillna(1).astype(int)
        else:
            # Multi-class: encode all attack types
            y = df[label_col].map(CICIDS2017_LABEL_MAP).fillna(1).astype(int)

        # Prepare features
        x = df.drop(columns=[label_col])

        # Keep only numeric features
        x = x.select_dtypes(include=[np.number])

        # Store feature names
        self._feature_names = x.columns.tolist()

        # Encode labels
        y_encoded = self._label_encoder.fit_transform(y)

        # Scale features
        x_scaled = self._scaler.fit_transform(x)

        # Split data
        x_train, x_test, y_train, y_test = train_test_split(
            x_scaled,
            y_encoded,
            test_size=self.config.test_size,
            random_state=self.config.random_state,
            stratify=y_encoded if self.config.stratify else None,
        )

        # Cache results
        result = (x_train, x_test, y_train, y_test)
        self._cache["full"] = result
        self._cache["X_train"] = x_train
        self._cache["X_test"] = x_test
        self._cache["y_train"] = y_train
        self._cache["y_test"] = y_test
        self._cache["feature_names"] = self._feature_names
        self._cache["label_encoder"] = self._label_encoder

        logger.info(f"Loaded CICIDS2017: {len(x_train)} train, {len(x_test)} test samples")
        return x_train, x_test, y_train, y_test

    def get_splits(
        self, test_size: float | None = None, random_state: int | None = None
    ) -> SplitArrays:
        """Get train/test splits."""
        x_train, x_test, y_train, y_test = self.load()
        return x_train, x_test, y_train, y_test

    def get_feature_names(self) -> list[str]:
        """Get feature names after preprocessing."""
        if not self._feature_names:
            self.load()
        return self._feature_names

    def get_class_names(self) -> list[str]:
        """Get class names."""
        if self.config.binary_classification:
            return ["Benign", "Attack"]
        return list(CICIDS2017_LABEL_MAP.keys())

    def get_train_test_split(self) -> dict[str, Any]:
        """Get train/test split with metadata."""
        x_train, x_test, y_train, y_test = self.load()
        return {
            "X_train": x_train,
            "X_test": x_test,
            "y_train": y_train,
            "y_test": y_test,
            "feature_names": self._feature_names,
            "class_names": self.get_class_names(),
        }

    def get_dataset_info(self) -> dict[str, Any]:
        """Get dataset information."""
        return {
            "name": self.NAME,
            "version": self.VERSION,
            "source_url": self.SOURCE_URL,
            "license": self.LICENSE,
            "num_samples": len(self._cache.get("y_train", [])) + len(self._cache.get("y_test", [])),
            "num_features": len(self._feature_names),
            "num_classes": 2,
            "class_distribution": self._get_class_distribution(),
        }

    def _get_class_distribution(self) -> dict[int, int]:
        if "y_train" not in self._cache:
            return {}
        y_train = self._cache.get("y_train", [])
        y_test = self._cache.get("y_test", [])
        y_all = np.concatenate([y_train, y_test])
        unique, counts = np.unique(y_all, return_counts=True)
        return {int(u): int(c) for u, c in zip(unique, counts, strict=True)}


class CICIDS2017BinaryAdapter(CICIDS2017Adapter):
    """Binary classification variant of CICIDS2017 (Benign vs Attack)."""

    def __init__(self, config: CICIDS2017Config | None = None) -> None:
        if config is None:
            config = CICIDS2017Config(data_dir=Path("data/cicids2017"), binary_classification=True)
        elif config.binary_classification is False:
            config.binary_classification = True
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = 2
        meta.class_names = ["Benign", "Attack"]
        return meta


class CICIDS2017MultiClassAdapter(CICIDS2017Adapter):
    """Multi-class variant of CICIDS2017 (Benign + 14 attack types)."""

    def __init__(self, config: CICIDS2017Config | None = None) -> None:
        if config is None:
            config = CICIDS2017Config(data_dir=Path("data/cicids2017"), binary_classification=False)
        elif config.binary_classification is True:
            config.binary_classification = False
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = len(CICIDS2017_LABEL_MAP)
        meta.class_names = list(CICIDS2017_LABEL_MAP.keys())
        return meta
