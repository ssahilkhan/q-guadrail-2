"""Tests for the ToN-IoT dataset adapter (``q_guardian.datasets.ton_iot``)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from q_guardian.datasets.ton_iot import ToNIoTAdapter, ToNIoTConfig


def _write_network_csv(directory: Path, rows: int = 200) -> None:
    """Write a small synthetic ToN-IoT network file with two features on very different scales."""
    rng = np.random.default_rng(0)
    lines = ["feature_large,feature_small,label"]
    for index in range(rows):
        label = "normal" if index % 2 == 0 else "dos"
        large = 1000.0 + rng.normal(0.0, 50.0)
        small = 0.001 + rng.normal(0.0, 0.0005)
        lines.append(f"{large},{small},{label}")
    (directory / "ToN-IoT_network.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _adapter(directory: Path) -> ToNIoTAdapter:
    # Categorical encoding is switched off so this test isolates the scaling step.
    config = ToNIoTConfig(
        data_dir=directory,
        merge_telemetry=False,
        merge_os=False,
        handle_categorical=False,
    )
    return ToNIoTAdapter(config)


def test_training_features_are_standardized(tmp_path: Path) -> None:
    """The split must use the scaled features, not the raw ones the scaler was fitted on."""
    _write_network_csv(tmp_path)

    x_train, x_test, y_train, y_test = _adapter(tmp_path).load()

    combined = np.vstack([np.asarray(x_train), np.asarray(x_test)])
    assert combined.shape == (200, 2)
    # StandardScaler is fitted on the full frame, so the full frame is standardized exactly.
    np.testing.assert_allclose(combined.mean(axis=0), 0.0, atol=1e-9)
    np.testing.assert_allclose(combined.std(axis=0), 1.0, atol=1e-9)
    assert len(y_train) == len(x_train)
    assert len(y_test) == len(x_test)
    assert len(x_train) + len(x_test) == 200


def test_split_features_are_not_the_raw_values(tmp_path: Path) -> None:
    _write_network_csv(tmp_path)

    x_train, _x_test, _y_train, _y_test = _adapter(tmp_path).load()

    # Raw feature_large is about 1000; a standardized feature is within a few sigma of 0.
    assert float(np.abs(np.asarray(x_train)).max()) < 10.0
