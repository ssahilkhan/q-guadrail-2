"""ToN-IoT Dataset Adapter.

Provides loading, preprocessing, and validation for the ToN-IoT dataset.

Dataset: ToN-IoT (The Next Generation IoT Network Traffic Dataset)
Source: https://www.unsw.adfa.edu.au/unsw-canberra-cyber/cybersecurity/ton-iot/
License: Academic research use

Features: Network, system, and application layer features
Classes: Normal, DoS, DDoS, Injection, Password, Scanning, XSS, Backdoor, MITM, Ransomware
Size: Multiple CSV files for different attack types
"""

from __future__ import annotations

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

# ToN-IoT attack categories
TON_IOT_LABEL_MAP = {
    "normal": 0,
    "dos": 1,
    "ddos": 2,
    "injection": 3,
    "password": 4,
    "scanning": 4,
    "xss": 4,
    "backdoor": 5,
    "mitm": 6,
    "ransomware": 7,
    "mirai": 8,
    "gafgyt": 8,
}

TON_IOT_BINARY_MAP = {"normal": 0, **{k: 1 for k in TON_IOT_LABEL_MAP if k != "normal"}}

# Expected files in ToN-IoT dataset
TON_IOT_EXPECTED_FILES = [
    "ToN-IoT_network.csv",
    "ToN-IoT_telemetry.csv",
    "ToN-IoT_operating_system.csv",
]


@dataclass
class ToNIoTConfig:
    """Configuration for ToN-IoT dataset loading."""

    data_dir: Path
    binary_classification: bool = True
    network_file: str = "ToN-IoT_network.csv"
    telemetry_file: str | None = "ToN-IoT_telemetry.csv"
    os_file: str | None = "ToN-IoT_operating_system.csv"
    # Neither merge is implemented. They default to off, and ``load`` raises
    # ``NotImplementedError`` if either is requested.
    merge_telemetry: bool = False
    merge_os: bool = False
    remove_identifier_features: bool = True
    handle_missing: bool = True
    handle_categorical: bool = True
    encode_categorical: str = "onehot"  # "onehot", "label", "target"
    test_size: float = 0.3
    random_state: int = 42
    stratify: bool = True
    cache_dir: Path | None = None


class ToNIoTAdapter(DatasetAdapter):
    """Adapter for ToN-IoT dataset."""

    NAME = "ToN-IoT"
    VERSION = "2020"
    SOURCE_URL = "https://www.unsw.adfa.edu.au/unsw-canberra-cyber/cybersecurity/ton-iot/"
    LICENSE = "Academic research use"
    EXPECTED_FILES: ClassVar[list[str]] = [
        "ToN-IoT_network.csv",
        "ToN-IoT_telemetry.csv",
        "ToN-IoT_operating_system.csv",
    ]

    def __init__(self, config: ToNIoTConfig | None = None) -> None:
        self.config = config or ToNIoTConfig(data_dir=Path("data/ton_iot"))
        self._cache: dict[str, Any] = {}
        self._label_encoder = LabelEncoder()
        self._scaler = StandardScaler()
        self._categorical_encoders: dict[str, LabelEncoder] = {}
        self._feature_names: list[str] = []

    @property
    def metadata(self) -> DatasetMetadata:
        return DatasetMetadata(
            name=self.NAME,
            version=self.VERSION,
            source_url=self.SOURCE_URL,
            license=self.LICENSE,
            num_samples=0,
            num_features=0,  # populated after load
            num_classes=2,
            class_names=["Normal", "Attack"],
            feature_names=[],  # populated after load
            label_names=["Normal", "Attack"],
            checksum="",
        )

    def validate_source(self, path: str | Path) -> bool:
        if not self.config.data_dir.exists():
            logger.warning(f"ToN-IoT data directory not found: {self.config.data_dir}")
            return False

        missing = []
        for fname in self.EXPECTED_FILES:
            fpath = self.config.data_dir / fname
            if not fpath.exists():
                missing.append(fname)

        if missing:
            logger.warning(f"Missing ToN-IoT files: {missing}")
            return False

        return True

    def load(self, force_reload: bool = False) -> SplitArrays:
        """Load and preprocess ToN-IoT dataset."""
        # Fail loudly instead of loading the network file alone and reporting a merged dataset.
        if self.config.merge_telemetry:
            raise NotImplementedError(
                "ToN-IoT telemetry merging (merge_telemetry=True) is not implemented; "
                "set merge_telemetry=False to load the network file alone."
            )
        if self.config.merge_os:
            raise NotImplementedError(
                "ToN-IoT OS-data merging (merge_os=True) is not implemented; "
                "set merge_os=False to load the network file alone."
            )

        cache_key = f"ton_iot_{self.config.binary_classification}"
        if not force_reload and cache_key in self._cache:
            return cast("SplitArrays", self._cache[cache_key])

        # Load network traffic data (primary)
        network_path = self.config.data_dir / self.config.network_file
        if not network_path.exists():
            raise FileNotFoundError(f"ToN-IoT network file not found: {network_path}")

        logger.info(f"Loading ToN-IoT network data from {network_path}")
        df = pd.read_csv(network_path, low_memory=False)
        logger.info(f"Loaded network data: {len(df)} samples")

        df = df.copy()

        # Drop identifier columns
        if self.config.remove_identifier_features:
            id_cols = ["src_ip", "dst_ip", "src_port", "dst_port", "timestamp", "flow_id"]
            df = df.drop(
                columns=[c for c in df.columns if c.lower() in [i.lower() for i in id_cols]],
                errors="ignore",
            )

        # Handle missing values
        if self.config.handle_missing:
            df = df.replace([np.inf, -np.inf], np.nan)
            initial_len = len(df)
            df = df.dropna()
            if len(df) < initial_len:
                logger.info(f"Dropped {initial_len - len(df)} rows with NaN values")

        # Handle categorical features
        if self.config.handle_categorical:
            categorical_cols = df.select_dtypes(include=["object", "category"]).columns.tolist()
            for col in categorical_cols:
                if self.config.encode_categorical == "onehot":
                    dummies = pd.get_dummies(df[col], prefix=col, dtype=float)
                    df = pd.concat([df.drop(columns=[col]), dummies], axis=1)
                elif self.config.encode_categorical == "label":
                    le = LabelEncoder()
                    df[col] = le.fit_transform(df[col].astype(str))
                    self._categorical_encoders[col] = le

        # Encode labels
        label_col = (
            "label"
            if "label" in df.columns
            else "attack_type"
            if "attack_type" in df.columns
            else "type"
        )
        if label_col not in df.columns:
            raise ValueError(f"Label column not found. Available columns: {df.columns.tolist()}")

        if self.config.binary_classification:
            y = df[label_col].map(TON_IOT_BINARY_MAP).fillna(1).astype(int)
        else:
            y = df[label_col].map(TON_IOT_LABEL_MAP).fillna(0).astype(int)

        # Prepare features
        x = df.drop(columns=[label_col], errors="ignore")
        x = x.select_dtypes(include=[np.number])  # Only numeric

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
            stratify=y if self.config.stratify else None,
        )

        # Cache results
        self._cache["full"] = (x_train, x_test, y_train, y_test)
        self._cache["feature_names"] = self._feature_names
        self._cache["label_encoder"] = self._label_encoder

        logger.info(f"Loaded ToN-IoT: {len(x_train)} train, {len(x_test)} test samples")
        return x_train, x_test, y_train, y_test

    def get_splits(
        self, test_size: float | None = None, random_state: int | None = None
    ) -> SplitArrays:
        x_train, x_test, y_train, y_test = self.load()
        return x_train, x_test, y_train, y_test

    def get_feature_names(self) -> list[str]:
        if not self._feature_names:
            self.load()
        return self._feature_names

    def get_class_names(self) -> list[str]:
        if self.config.binary_classification:
            return ["Normal", "Attack"]
        return list(TON_IOT_LABEL_MAP.keys())

    def get_train_test_split(self) -> dict[str, Any]:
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
        return {
            "name": self.NAME,
            "version": self.VERSION,
            "source_url": self.SOURCE_URL,
            "license": self.LICENSE,
            "num_samples": len(self._cache.get("y_train", [])) + len(self._cache.get("y_test", [])),
            "num_features": len(self._feature_names),
            "num_classes": 2 if self.config.binary_classification else len(TON_IOT_LABEL_MAP),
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


class ToNIoTBinaryAdapter(ToNIoTAdapter):
    """Binary classification variant of ToN-IoT."""

    def __init__(self, config: ToNIoTConfig | None = None) -> None:
        if config is None:
            config = ToNIoTConfig(data_dir=Path("data/ton_iot"), binary_classification=True)
        elif config.binary_classification is False:
            config.binary_classification = True
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = 2
        meta.class_names = ["Normal", "Attack"]
        return meta


class ToNIoTMultiClassAdapter(ToNIoTAdapter):
    """Multi-class variant of ToN-IoT (12 classes)."""

    def __init__(self, config: ToNIoTConfig | None = None) -> None:
        if config is None:
            config = ToNIoTConfig(data_dir=Path("data/ton_iot"), binary_classification=False)
        elif config.binary_classification is True:
            config.binary_classification = False
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = len(TON_IOT_LABEL_MAP)
        meta.class_names = list(TON_IOT_LABEL_MAP.keys())
        return meta
