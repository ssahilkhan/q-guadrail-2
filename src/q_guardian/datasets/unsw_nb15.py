"""UNSW-NB15 Dataset Adapter.

Provides loading, preprocessing, and validation for the UNSW-NB15 dataset.

Dataset: UNSW-NB15 Network Intrusion Dataset
Source: https://www.unsw.adfa.edu.au/unsw-nb15-dataset/
License: Academic research use

Features: 49 features (9 nominal, 40 continuous)
Classes: Normal, Generic, Exploits, Fuzzers, DoS, Reconnaissance, Analysis, Backdoor,
Shellcode, Worms
Size: ~2.5M records (training: 175,341, testing: 175,341)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, cast

import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder, StandardScaler

from q_guardian.datasets.base import DatasetAdapter, DatasetMetadata

logger = logging.getLogger(__name__)

# (X_train, X_test, y_train, y_test): X_* are numpy arrays, y_* are pandas Series
SplitData = tuple[Any, Any, Any, Any]

# UNSW-NB15 column names (49 features + label)
UNSW_NB15_COLUMNS = [
    "srcip",
    "sport",
    "dstip",
    "dsport",
    "proto",
    "state",
    "dur",
    "sbytes",
    "dbytes",
    "sttl",
    "dttl",
    "sloss",
    "dloss",
    "service",
    "Sload",
    "Dload",
    "Spkts",
    "Dpkts",
    "swin",
    "dwin",
    "stcpb",
    "dtcpb",
    "tcprtt",
    "synack",
    "ackdat",
    "smean",
    "dmean",
    "trans_depth",
    "response_body_len",
    "ct_srv_src",
    "ct_state_ttl",
    "ct_dst_ltm",
    "ct_src_ltm",
    "ct_src_dport_ltm",
    "ct_dst_sport_ltm",
    "ct_dst_src_ltm",
    "is_ftp_login",
    "ct_ftp_cmd",
    "ct_flw_http_mthd",
    "ct_src_ltm",
    "ct_srv_dst",
    "is_sm_ips_ports",
    "attack_cat",
    "label",
]

# Label mapping for UNSW-NB15
UNSW_NB15_LABEL_MAP = {
    "Normal": 0,
    "Generic": 1,
    "Exploits": 2,
    "Fuzzers": 3,
    "DoS": 4,
    "Reconnaissance": 5,
    "Analysis": 6,
    "Backdoor": 7,
    "Shellcode": 8,
    "Worms": 9,
}

# Binary label map
UNSW_NB15_BINARY_MAP = {"Normal": 0, **{k: 1 for k in UNSW_NB15_LABEL_MAP if k != "Normal"}}

# Nominal (categorical) features
UNSW_NOMINAL_FEATURES = ["srcip", "dstip", "proto", "state", "service", "attack_cat"]

# Features to drop (identifiers, redundant)
UNSW_DROP_FEATURES = ["srcip", "dstip", "attack_cat"]


@dataclass
class UNSWNB15Config:
    """Configuration for UNSW-NB15 dataset loading."""

    data_dir: Path
    train_file: str = "UNSW_NB15_training-set.csv"
    test_file: str = "UNSW_NB15_testing-set.csv"
    binary_classification: bool = True
    remove_identifier_features: bool = True
    handle_missing: bool = True
    handle_categorical: bool = True
    encode_categorical: str = "onehot"  # "onehot", "label", "target"
    test_size: float = 0.3
    random_state: int = 42
    stratify: bool = True
    cache_dir: Path | None = None


class UNSWNB15Adapter(DatasetAdapter):
    """Adapter for UNSW-NB15 dataset."""

    NAME = "UNSW-NB15"
    VERSION = "1.0"
    SOURCE_URL = "https://www.unsw.adfa.edu.au/unsw-nb15-dataset/"
    LICENSE = "Academic research use"
    EXPECTED_FILES: ClassVar[list[str]] = [
        "UNSW_NB15_training-set.csv",
        "UNSW_NB15_testing-set.csv",
    ]

    def __init__(self, config: UNSWNB15Config | None = None) -> None:
        self.config = config or UNSWNB15Config(data_dir=Path("data/unsw_nb15"))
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
            num_features=49 - 3,  # minus dropped columns
            num_classes=2,
            class_names=["Normal", "Attack"],
            feature_names=[],  # populated after load
            label_names=["Normal", "Attack"],
            checksum="",
        )

    def validate_source(self, path: str | Path) -> bool:
        """Validate that source files exist."""
        if not self.config.data_dir.exists():
            logger.warning(f"UNSW-NB15 data directory not found: {self.config.data_dir}")
            return False

        missing = []
        for fname in self.EXPECTED_FILES:
            fpath = self.config.data_dir / fname
            if not fpath.exists():
                missing.append(fname)

        if missing:
            logger.warning(f"Missing UNSW-NB15 files: {missing}")
            return False

        return True

    def load(self, force_reload: bool = False) -> SplitData:
        """Load and preprocess UNSW-NB15 dataset."""
        cache_key = f"unsw_nb15_{self.config.binary_classification}"
        if not force_reload and cache_key in self._cache:
            return cast("SplitData", self._cache[cache_key])

        # Load training and test sets
        train_path = self.config.data_dir / self.config.train_file
        test_path = self.config.data_dir / self.config.test_file

        if not train_path.exists() or not test_path.exists():
            raise FileNotFoundError(f"UNSW-NB15 files not found in {self.config.data_dir}")

        logger.info("Loading UNSW-NB15 training set...")
        train_df = pd.read_csv(train_path, low_memory=False)
        test_df = pd.read_csv(test_path, low_memory=False)

        logger.info(f"Loaded training: {len(train_df)} samples, test: {len(test_df)} samples")

        # Combine for consistent preprocessing
        train_df["_split"] = "train"
        test_df["_split"] = "test"
        df = pd.concat([train_df, test_df], ignore_index=True)

        # Drop identifier columns
        if self.config.remove_identifier_features:
            df = df.drop(
                columns=[c for c in UNSW_DROP_FEATURES if c in df.columns], errors="ignore"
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
            categorical_cols = [c for c in UNSW_NOMINAL_FEATURES if c in df.columns]
            for col in categorical_cols:
                if self.config.encode_categorical == "onehot":
                    dummies = pd.get_dummies(df[col], prefix=col, dtype=float)
                    df = pd.concat([df.drop(columns=[col]), dummies], axis=1)
                elif self.config.encode_categorical == "label":
                    le = LabelEncoder()
                    df[col] = le.fit_transform(df[col].astype(str))
                    self._categorical_encoders[col] = le
                elif self.config.encode_categorical == "target" and "label" in df.columns:
                    # Target encoding (mean of target per category)
                    target_mean = df.groupby(col)["label"].mean()
                    df[col] = df[col].map(target_mean)

        # Encode labels
        label_col = "label"
        if label_col not in df.columns:
            raise ValueError(f"Label column '{label_col}' not found")

        if self.config.binary_classification:
            y = df[label_col].map(UNSW_NB15_BINARY_MAP).fillna(1).astype(int)
        else:
            y = df[label_col].map(UNSW_NB15_LABEL_MAP).fillna(10).astype(int)

        # Prepare features
        x = df.drop(columns=[label_col, "_split"], errors="ignore")
        x = x.select_dtypes(include=[np.number])  # Only numeric

        self._feature_names = x.columns.tolist()

        # Fit the label encoder (kept on the adapter / cache); the split below uses the
        # raw integer labels, so the encoded array is not needed.
        self._label_encoder.fit(y)

        # Scale features
        x_scaled = self._scaler.fit_transform(x)

        # Split back to train/test
        train_mask = df["_split"] == "train"
        test_mask = df["_split"] == "test"

        x_train = x_scaled[train_mask]
        x_test = x_scaled[test_mask]
        y_train = y[train_mask]
        y_test = y[test_mask]

        # Cache results
        self._cache["full"] = (x_train, x_test, y_train, y_test)
        self._cache["feature_names"] = self._feature_names
        self._cache["label_encoder"] = self._label_encoder

        logger.info(f"Loaded UNSW-NB15: {len(x_train)} train, {len(x_test)} test samples")
        return x_train, x_test, y_train, y_test

    def get_splits(
        self, test_size: float | None = None, random_state: int | None = None
    ) -> SplitData:
        x_train, x_test, y_train, y_test = self.load()
        return x_train, x_test, y_train, y_test

    def get_feature_names(self) -> list[str]:
        if not self._feature_names:
            self.load()
        return self._feature_names

    def get_class_names(self) -> list[str]:
        if self.config.binary_classification:
            return ["Normal", "Attack"]
        return list(UNSW_NB15_LABEL_MAP.keys())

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
            "num_classes": 2 if self.config.binary_classification else 10,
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


class UNSWNB15BinaryAdapter(UNSWNB15Adapter):
    """Binary classification variant of UNSW-NB15."""

    def __init__(self, config: UNSWNB15Config | None = None) -> None:
        if config is None:
            config = UNSWNB15Config(data_dir=Path("data/unsw_nb15"), binary_classification=True)
        elif config.binary_classification is False:
            config.binary_classification = True
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = 2
        meta.class_names = ["Normal", "Attack"]
        return meta


class UNSWNB15MultiClassAdapter(UNSWNB15Adapter):
    """Multi-class variant of UNSW-NB15 (10 classes)."""

    def __init__(self, config: UNSWNB15Config | None = None) -> None:
        if config is None:
            config = UNSWNB15Config(data_dir=Path("data/unsw_nb15"), binary_classification=False)
        elif config.binary_classification is True:
            config.binary_classification = False
        super().__init__(config)

    @property
    def metadata(self) -> DatasetMetadata:
        meta = super().metadata
        meta.num_classes = len(UNSW_NB15_LABEL_MAP)
        meta.class_names = list(UNSW_NB15_LABEL_MAP.keys())
        return meta
