"""Quantum feature preprocessing: scaling, selection, serialisation, encoding and kernel validity.

These are deterministic unit tests on synthetic data. The one circuit test runs the real SWAP-test
kernel on the local statevector simulator (no hardware, no external service).
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumFeatureMapConfig
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.preprocessing import (
    QuantumFeaturePreprocessor,
    QuantumPreprocessingError,
    exact_product_kernel,
)


def _data(n: int = 400, seed: int = 0) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Seven columns: two informative, one heavy-tailed size, one duplicate, one constant, noise."""
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, size=n)
    informative = rng.normal(loc=y * 1.5, scale=1.0)
    keyword_count = rng.poisson(lam=0.3 + 2.0 * y).astype(float)
    length = np.exp(rng.normal(loc=5.0 + 0.2 * y, scale=1.1))  # log-normal, heavy right tail
    x = np.column_stack(
        [
            length,  # 0 heavy tail
            informative,  # 1 informative
            keyword_count,  # 2 informative count
            informative * 3.0 + 1.0,  # 3 exact linear duplicate of 1
            np.full(n, 7.0),  # 4 zero variance
            rng.normal(size=n),  # 5 pure noise
            rng.normal(size=n),  # 6 pure noise
        ]
    )
    return x, y, ["length", "informative", "keywords", "informative_dup", "constant", "n1", "n2"]


def _fit(**kw) -> tuple[QuantumFeaturePreprocessor, np.ndarray, np.ndarray]:
    x, y, names = _data()
    pre = QuantumFeaturePreprocessor(**{"n_features": 3, **kw}).fit(x, y, names)
    return pre, x, y


# ── scaling ──────────────────────────────────────────────────────────────────


def test_angles_stay_inside_zero_to_pi() -> None:
    pre, x, _ = _fit()
    ang = pre.transform(x)
    assert ang.shape == (len(x), 3)
    assert ang.min() >= 0.0 and ang.max() <= math.pi + 1e-12


def test_outliers_stay_distinct_where_the_old_hard_clip_collapsed_them() -> None:
    """The v1 path clipped standardised features to (-3, 3): every outlier became the same angle."""
    pre, x, _ = _fit(feature_indices=[0, 1, 2])
    probe = np.tile(x.mean(axis=0), (3, 1))
    probe[:, 0] = [2_000.0, 20_000.0, 200_000.0]  # three very different, very large lengths
    new = pre.transform(probe)[:, 0]
    assert len(set(np.round(new, 9))) == 3 and np.all(np.diff(new) > 0)

    mean, std = x[:, 0].mean(), x[:, 0].std()
    old = (np.clip((probe[:, 0] - mean) / std, -3, 3) + 3) / 6 * math.pi
    assert len(set(np.round(old, 9))) == 1  # the legacy encoding cannot tell them apart


def test_heavy_tailed_non_negative_column_gets_log_transform_and_others_do_not() -> None:
    pre, _, _ = _fit(feature_indices=[0, 1, 2])
    assert pre.columns[0]["log1p"] is True
    assert pre.columns[1]["log1p"] is False


def test_bulk_of_the_data_uses_most_of_the_angle_range() -> None:
    pre, x, _ = _fit(feature_indices=[0, 1, 2])
    ang = pre.transform(x)
    for k in range(3):
        lo, hi = np.percentile(ang[:, k], [5, 95])
        assert (hi - lo) > 0.5 * math.pi, f"column {k} bulk spans only {hi - lo:.2f} rad"


def test_features_are_scaled_independently() -> None:
    pre, _, _ = _fit(feature_indices=[0, 1, 2])
    params = [pre.columns[j] for j in (0, 1, 2)]
    assert len({round(p["scale"], 6) for p in params}) == 3


# ── train-only fitting, determinism ──────────────────────────────────────────


def test_fit_uses_only_the_rows_it_is_given() -> None:
    x, y, names = _data()
    train, test = slice(0, 300), slice(300, 400)
    pre = QuantumFeaturePreprocessor(n_features=3).fit(x[train], y[train], names)
    before = json.dumps(pre.to_dict(), sort_keys=True)
    pre.transform(x[test])  # transforming unseen rows must not change anything
    assert json.dumps(pre.to_dict(), sort_keys=True) == before
    other = QuantumFeaturePreprocessor(n_features=3).fit(x[test], y[test], names)
    assert other.fingerprint() != pre.fingerprint()  # fitted parameters really come from the rows


def test_fit_is_deterministic() -> None:
    a, _, _ = _fit()
    b, _, _ = _fit()
    assert a.fingerprint() == b.fingerprint()
    assert a.selected == b.selected


def test_transform_is_pure_and_repeatable() -> None:
    pre, x, _ = _fit()
    assert np.array_equal(pre.transform(x), pre.transform(x))
    assert np.array_equal(pre.transform(x[0]), pre.transform(x[:1]))


# ── selection, zero variance ─────────────────────────────────────────────────


def test_zero_variance_columns_are_excluded_explicitly() -> None:
    pre, _, _ = _fit(n_features=4)
    assert pre.fit_report["excluded_columns"]["constant"] == "zero_variance"
    assert 4 not in pre.selected


def test_selection_prefers_informative_columns_and_skips_duplicates() -> None:
    pre, _, _ = _fit(n_features=3)
    names = pre.fit_report["selected_names"]
    assert "informative" in names and "keywords" in names
    assert not ({"informative", "informative_dup"} <= set(names))  # redundant pair never both


def test_requesting_an_unusable_column_is_an_error_not_a_silent_swap() -> None:
    x, y, names = _data()
    with pytest.raises(QuantumPreprocessingError):
        QuantumFeaturePreprocessor(n_features=2, feature_indices=[1, 4]).fit(x, y, names)


def test_selection_is_train_only_label_flip_changes_the_choice() -> None:
    x, y, names = _data()
    a = QuantumFeaturePreprocessor(n_features=2).fit(x, y, names)
    shuffled = np.random.default_rng(1).permutation(y)  # labels decoupled from features
    b = QuantumFeaturePreprocessor(n_features=2).fit(x, shuffled, names)
    assert (
        a.fit_report["univariate_auc_top10"][0]["auc"]
        != b.fit_report["univariate_auc_top10"][0]["auc"]
    )


# ── refusal of bad input ─────────────────────────────────────────────────────


def test_non_finite_and_wrong_width_inputs_are_refused() -> None:
    pre, x, _ = _fit()
    bad = x[:2].copy()
    bad[0, 1] = np.nan
    with pytest.raises(QuantumPreprocessingError, match="finite"):
        pre.transform(bad)
    with pytest.raises(QuantumPreprocessingError, match="columns"):
        pre.transform(x[:2, :4])
    unfitted = QuantumFeaturePreprocessor(n_features=3)
    with pytest.raises(QuantumPreprocessingError, match="fit"):
        unfitted.transform(x)


def test_fit_rejects_single_class_and_non_finite_training_data() -> None:
    x, y, names = _data()
    with pytest.raises(QuantumPreprocessingError, match="both classes"):
        QuantumFeaturePreprocessor(n_features=3).fit(x, np.zeros_like(y), names)
    x[0, 0] = np.inf
    with pytest.raises(QuantumPreprocessingError, match="finite"):
        QuantumFeaturePreprocessor(n_features=3).fit(x, y, names)


def test_angle_span_wider_than_pi_is_rejected_because_ry_would_alias() -> None:
    with pytest.raises(QuantumPreprocessingError, match="injective"):
        QuantumFeaturePreprocessor(n_features=3, angle_span=2 * math.pi)


# ── serialisation ────────────────────────────────────────────────────────────


def test_round_trip_through_json_gives_the_identical_transform() -> None:
    pre, x, _ = _fit()
    blob = json.dumps(pre.to_dict())  # must be plain JSON
    clone = QuantumFeaturePreprocessor.from_dict(json.loads(blob))
    assert np.array_equal(pre.transform(x), clone.transform(x))
    assert clone.fingerprint() == pre.fingerprint()
    assert clone.selected == pre.selected and clone.feature_names == pre.feature_names


def test_unknown_description_version_is_refused() -> None:
    pre, _, _ = _fit()
    data = pre.to_dict()
    data["version"] = 99
    with pytest.raises(QuantumPreprocessingError, match="unsupported"):
        QuantumFeaturePreprocessor.from_dict(data)


# ── encoding differentiation and kernel validity ─────────────────────────────


def test_different_inputs_give_different_encoded_states() -> None:
    pre, x, _ = _fit()
    diag = pre.diagnostics(x)
    assert diag["n_distinct_encoded_samples"] >= 0.95 * len(x)
    kern = diag["kernel_pairwise_exact"]
    assert kern["std"] > 0.05 and kern["pct_gt_0.99"] < 5.0  # not collapsed toward a constant
    assert kern["effective_rank_participation_ratio"] > 2.0


def test_exact_kernel_is_symmetric_unit_diagonal_bounded_and_psd() -> None:
    pre, x, _ = _fit()
    ang = pre.transform(x[:150])
    k = exact_product_kernel(ang, ang)
    assert np.allclose(k, k.T) and np.allclose(np.diag(k), 1.0)
    assert k.min() >= 0.0 and k.max() <= 1.0 + 1e-12
    assert np.linalg.eigvalsh(k).min() > -1e-9


@pytest.mark.parametrize("qubits", [3, 5])
def test_exact_kernel_matches_the_swap_test_circuit(qubits: int) -> None:
    """The analytic product kernel is the quantity the circuit estimates (up to shot noise)."""
    rng = np.random.default_rng(3)
    angles = rng.uniform(0.0, math.pi, size=(6, qubits))
    shots = 8192
    backend = LocalSimulatorBackend(num_qubits=qubits, shots=shots, seed=11)
    fmap = AngleEncodingMap(
        num_qubits=qubits, config=QuantumFeatureMapConfig(normalize_features=False)
    )
    estimator = QuantumKernelEstimator(feature_map=fmap, backend=backend, shots=shots)
    exact = exact_product_kernel(angles, angles)
    errs = [
        abs(estimator.evaluate(angles[i].tolist(), angles[j].tolist()) - exact[i, j])
        for i in range(6)
        for j in range(i, 6)
    ]
    assert max(errs) < 0.05, f"circuit kernel deviates from the analytic kernel by {max(errs):.3f}"


def test_encoder_passes_angles_through_unchanged_when_normalisation_is_off() -> None:
    fmap = AngleEncodingMap(num_qubits=3, config=QuantumFeatureMapConfig(normalize_features=False))
    gates = fmap.encode([0.1, 1.5, 3.0]).circuit["gates"]
    assert [g["params"][0] for g in gates] == [0.1, 1.5, 3.0]


def test_rankdata_matches_scipy_including_ties_and_nan() -> None:
    from q_guardian.quantum.preprocessing import _rankdata

    stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(0)
    cases = [
        rng.normal(size=50),
        rng.integers(0, 4, size=40).astype(float),
        np.array([2.0, 2.0, 2.0]),
        np.array([5.0]),
        np.array([], dtype=float),
    ]
    for values in cases:
        assert np.array_equal(_rankdata(values), stats.rankdata(values))
    with_nan = np.array([1.0, np.nan, 2.0])
    assert np.isnan(_rankdata(with_nan)).all()
    assert np.isnan(stats.rankdata(with_nan)).all()
