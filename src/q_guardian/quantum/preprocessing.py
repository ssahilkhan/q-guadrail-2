"""Train-only, per-feature preprocessing for the quantum angle encoding.

Why this exists
---------------
The angle encoding maps each feature to one rotation angle, so the kernel is only as informative
as the angles. The original path standardised every feature with one ``StandardScaler`` and then
hard-clipped to a shared ``(-3, 3)`` window for the *first five* columns of the feature vector.
Measured on ``quantum_model_v1`` that had four concrete weaknesses (see
``research/experiments/quantum_integration_phase3``):

* heavy-tailed size features (``length``, ``word_count``, ``token_estimate``) put 1.8-2.5 % of
  samples beyond the window, where every distinct value collapsed to the same angle, and the
  outliers stretched the scale so the bulk of the data used only a narrow slice of the angle range
  (kernel off-diagonals concentrated near 1, effective rank 1.7);
* the five columns were chosen by position, not by information: four of them are near-collinear
  size proxies and none is a lexical injection signal;
* one shared range was used for features with unrelated distributions;
* nothing about the transformation was stored beside the artifact in an inspectable form.

What it does
------------
Everything is fitted on the rows given to :meth:`fit` (the training rows) and nowhere else:

1. Columns with no spread are excluded explicitly (``zero_variance`` / ``no_spread``).
2. Each remaining column gets its own monotone transform: ``log1p`` for non-negative, strongly
   right-skewed columns (chosen from training skewness), then robust centring and scaling
   (median and IQR/1.349, falling back to the standard deviation when the IQR is zero).
3. A smooth, strictly monotone squash ``u = (1 + tanh(z / w)) / 2`` replaces hard clipping, so
   distinct inputs stay distinct (only float-precision saturation remains, and it is measured).
4. ``n_features`` columns are chosen by training-set univariate AUC with a rank-correlation
   redundancy filter; ties break by column index, so the choice is deterministic.
5. The angle is ``angle_span * u`` with ``angle_span <= pi``: ``Ry(theta)`` is injective on
   ``[0, pi]`` so two different values never map to the same state.

``transform`` is the single function used for training, validation, inference and after reload.
It is pure (no randomness, no state change) and refuses non-finite input rather than guessing.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import numpy as np

PREPROCESSOR_VERSION = 1
_EPS = 1e-12


class QuantumPreprocessingError(ValueError):
    """The preprocessor cannot be fitted, or an input cannot be transformed."""


def _skewness(values: np.ndarray) -> float:
    std = float(values.std())
    if std < _EPS:
        return 0.0
    return float(np.mean(((values - values.mean()) / std) ** 3))


def _rankdata(values: np.ndarray) -> np.ndarray:
    """Average ranks (tied values share the mean rank); same result as ``scipy.stats.rankdata``.

    Implemented with NumPy so the module needs no untyped third-party import. A NaN anywhere
    gives all-NaN ranks, as scipy's default ``nan_policy="propagate"`` does.
    """
    arr = np.asarray(values, dtype=float).ravel()
    if arr.size == 0:
        return arr.copy()
    if np.isnan(arr).any():
        return np.full(arr.shape, np.nan)
    order = np.argsort(arr, kind="mergesort")
    sorted_values = arr[order]
    new_group = np.concatenate(([True], sorted_values[1:] != sorted_values[:-1]))
    group_of = np.cumsum(new_group) - 1
    starts = np.nonzero(new_group)[0]
    ends = np.append(starts[1:], arr.size)
    ranks = np.empty(arr.size, dtype=float)
    ranks[order] = ((starts + ends + 1) / 2.0)[group_of]
    return ranks


def _auc(y: np.ndarray, values: np.ndarray) -> float:
    """ROC-AUC of ``values`` as a score for class 1 (Mann-Whitney U, ties averaged)."""
    ranks = _rankdata(values)
    pos = y == 1
    n_pos, n_neg = int(pos.sum()), int((~pos).sum())
    if n_pos == 0 or n_neg == 0:
        return 0.5
    return float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = _rankdata(a), _rankdata(b)
    if ra.std() < _EPS or rb.std() < _EPS:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


class QuantumFeaturePreprocessor:
    """Fitted mapping from the raw ML feature vector to ``n_features`` rotation angles."""

    def __init__(
        self,
        *,
        n_features: int = 5,
        angle_span: float = math.pi,
        squash_width: float = 2.0,
        log_skew_threshold: float = 1.0,
        redundancy_threshold: float = 0.85,
        feature_indices: list[int] | None = None,
    ) -> None:
        if not 1 <= n_features <= 16:
            msg = f"n_features must be between 1 and 16, got {n_features}"
            raise QuantumPreprocessingError(msg)
        if not 0 < angle_span <= math.pi + 1e-9:
            msg = (
                "angle_span must be in (0, pi]: Ry(theta) is only injective on [0, pi], so a "
                f"wider span would map different values to the same state (got {angle_span})"
            )
            raise QuantumPreprocessingError(msg)
        if squash_width <= 0:
            msg = f"squash_width must be positive, got {squash_width}"
            raise QuantumPreprocessingError(msg)
        self.n_features = n_features
        self.angle_span = float(angle_span)
        self.squash_width = float(squash_width)
        self.log_skew_threshold = float(log_skew_threshold)
        self.redundancy_threshold = float(redundancy_threshold)
        self.requested_indices = list(feature_indices) if feature_indices is not None else None

        self.fitted = False
        self.n_input_features = 0
        self.feature_names: list[str] = []
        self.selected: list[int] = []
        self.columns: dict[int, dict[str, Any]] = {}  # per selected column fitted parameters
        self.fit_report: dict[str, Any] = {}

    # ── fit ──────────────────────────────────────────────────────────────

    def fit(
        self,
        x: Any,
        y: Any,
        feature_names: list[str] | None = None,
    ) -> QuantumFeaturePreprocessor:
        """Fit on training rows only. ``x`` is the *raw* (unscaled) feature matrix."""
        xa = np.asarray(x, dtype=np.float64)
        ya = np.asarray(y).astype(int)
        if xa.ndim != 2 or xa.shape[0] != ya.shape[0] or xa.shape[0] < 4:
            msg = f"x must be 2-D with one row per label and at least 4 rows, got {xa.shape}"
            raise QuantumPreprocessingError(msg)
        if not np.isfinite(xa).all():
            msg = "training features must be finite (NaN or infinity found)"
            raise QuantumPreprocessingError(msg)
        if len(set(ya.tolist())) < 2:
            msg = "preprocessing needs both classes in the training rows"
            raise QuantumPreprocessingError(msg)
        d = xa.shape[1]
        if d < self.n_features:
            msg = f"only {d} input columns for {self.n_features} requested features"
            raise QuantumPreprocessingError(msg)
        names = list(feature_names) if feature_names is not None else [f"f{i}" for i in range(d)]
        if len(names) != d:
            msg = f"{len(names)} feature names for {d} columns"
            raise QuantumPreprocessingError(msg)

        params: dict[int, dict[str, Any]] = {}
        excluded: dict[str, str] = {}
        for j in range(d):
            col = xa[:, j]
            if float(np.ptp(col)) < _EPS:
                excluded[names[j]] = "zero_variance"
                continue
            use_log = bool(col.min() >= 0.0 and _skewness(col) > self.log_skew_threshold)
            z0 = np.log1p(col) if use_log else col
            center = float(np.median(z0))
            q75, q25 = np.percentile(z0, [75, 25])
            scale = float(q75 - q25) / 1.349
            scale_source = "iqr"
            if scale < _EPS:
                scale, scale_source = float(z0.std()), "std"
            if scale < _EPS:
                excluded[names[j]] = "no_spread"
                continue
            u = self._squash((z0 - center) / scale)
            params[j] = {
                "log1p": use_log,
                "center": center,
                "scale": scale,
                "scale_source": scale_source,
                "train_min": float(col.min()),
                "train_max": float(col.max()),
                "auc": _auc(ya, col),
                "_u": u,
            }

        if self.requested_indices is not None:
            bad = [i for i in self.requested_indices if i not in params]
            if bad or len(self.requested_indices) != self.n_features:
                msg = f"requested feature indices {self.requested_indices} are not all usable"
                raise QuantumPreprocessingError(msg)
            chosen, relaxed = list(self.requested_indices), False
        else:
            chosen, relaxed = self._select(params)
        if len(chosen) < self.n_features:
            msg = (
                f"only {len(chosen)} usable columns (excluded: {excluded}) "
                f"for {self.n_features} requested features"
            )
            raise QuantumPreprocessingError(msg)

        self.n_input_features = d
        self.feature_names = names
        self.selected = chosen
        self.columns = {j: {k: v for k, v in params[j].items() if k != "_u"} for j in chosen}
        ranking = sorted(params, key=lambda j: (-abs(params[j]["auc"] - 0.5), j))
        self.fit_report = {
            "n_train_rows": int(xa.shape[0]),
            "train_attack_fraction": float(ya.mean()),
            "n_input_columns": d,
            "excluded_columns": excluded,
            "redundancy_relaxed": relaxed,
            "selected_names": [names[j] for j in chosen],
            "univariate_auc_top10": [
                {"name": names[j], "index": j, "auc": round(params[j]["auc"], 4)}
                for j in ranking[:10]
            ],
        }
        self.fitted = True
        return self

    def _squash(self, z: np.ndarray) -> np.ndarray:
        return 0.5 * (1.0 + np.tanh(z / self.squash_width))

    def _select(self, params: dict[int, dict[str, Any]]) -> tuple[list[int], bool]:
        """Greedy: strongest univariate AUC first, skipping near-duplicate columns."""
        order = sorted(params, key=lambda j: (-abs(params[j]["auc"] - 0.5), j))
        chosen: list[int] = []
        for j in order:
            if len(chosen) == self.n_features:
                break
            if all(
                abs(_spearman(params[j]["_u"], params[c]["_u"])) < self.redundancy_threshold
                for c in chosen
            ):
                chosen.append(j)
        relaxed = False
        if len(chosen) < self.n_features:
            relaxed = True
            for j in order:
                if len(chosen) == self.n_features:
                    break
                if j not in chosen:
                    chosen.append(j)
        return chosen, relaxed

    # ── transform ────────────────────────────────────────────────────────

    def transform(self, x: Any) -> np.ndarray:
        """Map raw feature rows to angles in ``[0, angle_span]``; shape ``(m, n_features)``."""
        if not self.fitted:
            msg = "QuantumFeaturePreprocessor.fit() must be called before transform()"
            raise QuantumPreprocessingError(msg)
        xa = np.atleast_2d(np.asarray(x, dtype=np.float64))
        if xa.ndim != 2 or xa.shape[1] != self.n_input_features:
            msg = (
                f"expected {self.n_input_features} raw feature columns, got shape {xa.shape}; "
                "the preprocessor must see the same feature vector it was fitted on"
            )
            raise QuantumPreprocessingError(msg)
        if not np.isfinite(xa).all():
            msg = "features must be finite numbers (got NaN or infinity)"
            raise QuantumPreprocessingError(msg)
        out = np.empty((xa.shape[0], len(self.selected)), dtype=np.float64)
        for k, j in enumerate(self.selected):
            p = self.columns[j]
            col = xa[:, j]
            # log1p is undefined below -1 and a non-negative column fitted with log1p cannot
            # legitimately go negative, so the transform is applied to max(x, 0).
            z0 = np.log1p(np.maximum(col, 0.0)) if p["log1p"] else col
            out[:, k] = self.angle_span * self._squash((z0 - p["center"]) / p["scale"])
        return out

    # ── diagnostics ──────────────────────────────────────────────────────

    def diagnostics(self, x: Any, *, max_kernel_rows: int = 600) -> dict[str, Any]:
        """Distribution and encoding diagnostics of ``x`` under this fitted transform."""
        xa = np.asarray(x, dtype=np.float64)
        ang = self.transform(xa)
        per_feature: dict[str, Any] = {}
        for k, j in enumerate(self.selected):
            raw = xa[:, j]
            p = self.columns[j]
            u = ang[:, k] / self.angle_span
            per_feature[self.feature_names[j]] = {
                "raw": _dist(raw),
                "transform": "log1p+robust+tanh" if p["log1p"] else "robust+tanh",
                "angle": _dist(ang[:, k]),
                "pct_saturated_1e-3": float(100 * np.mean((u < 1e-3) | (u > 1 - 1e-3))),
                "pct_outside_train_range": float(
                    100 * np.mean((raw < p["train_min"]) | (raw > p["train_max"]))
                ),
                "n_distinct_raw": len(np.unique(raw)),
                "n_distinct_angle": len(np.unique(np.round(ang[:, k], 9))),
            }
        rows = ang[:max_kernel_rows]
        kern = exact_product_kernel(rows, rows)
        off = kern[np.triu_indices_from(kern, 1)]
        eig = np.linalg.eigvalsh(kern).clip(0)
        return {
            "n_rows": int(xa.shape[0]),
            "per_feature": per_feature,
            "n_distinct_encoded_samples": len(np.unique(np.round(ang, 9), axis=0)),
            "kernel_pairwise_exact": {
                "n_rows": int(rows.shape[0]),
                "mean": float(off.mean()),
                "std": float(off.std()),
                "quantiles_0_5_25_50_75_95_100": [
                    float(np.percentile(off, q)) for q in (0, 5, 25, 50, 75, 95, 100)
                ],
                "pct_gt_0.99": float(100 * np.mean(off > 0.99)),
                "effective_rank_participation_ratio": float(eig.sum() ** 2 / (eig**2).sum()),
            },
        }

    # ── persistence ──────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        if not self.fitted:
            msg = "cannot serialise an unfitted preprocessor"
            raise QuantumPreprocessingError(msg)
        return {
            "version": PREPROCESSOR_VERSION,
            "kind": "quantum_feature_preprocessor",
            "config": {
                "n_features": self.n_features,
                "angle_span": self.angle_span,
                "squash_width": self.squash_width,
                "log_skew_threshold": self.log_skew_threshold,
                "redundancy_threshold": self.redundancy_threshold,
                "requested_indices": self.requested_indices,
            },
            "n_input_features": self.n_input_features,
            "feature_names": self.feature_names,
            "selected": self.selected,
            "columns": {str(j): self.columns[j] for j in self.selected},
            "fit_report": self.fit_report,
        }

    def fingerprint(self) -> str:
        """sha256 of the canonical JSON of everything that affects ``transform``."""
        body = self.to_dict()
        body.pop("fit_report", None)
        blob = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode()).hexdigest()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QuantumFeaturePreprocessor:
        if data.get("kind") != "quantum_feature_preprocessor" or data.get("version") != (
            PREPROCESSOR_VERSION
        ):
            msg = f"unsupported preprocessor description: {data.get('kind')} v{data.get('version')}"
            raise QuantumPreprocessingError(msg)
        cfg = data["config"]
        pre = cls(
            n_features=cfg["n_features"],
            angle_span=cfg["angle_span"],
            squash_width=cfg["squash_width"],
            log_skew_threshold=cfg["log_skew_threshold"],
            redundancy_threshold=cfg["redundancy_threshold"],
            feature_indices=cfg["requested_indices"],
        )
        pre.n_input_features = int(data["n_input_features"])
        pre.feature_names = list(data["feature_names"])
        pre.selected = [int(j) for j in data["selected"]]
        pre.columns = {int(j): dict(v) for j, v in data["columns"].items()}
        pre.fit_report = dict(data.get("fit_report", {}))
        pre.fitted = True
        return pre


def exact_product_kernel(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Noise-free fidelity kernel of the ``Ry``-on-``|0>`` angle encoding.

    For a product of single-qubit states, ``|<phi(x)|phi(x')>|^2 = prod_i cos^2((a_i - a'_i)/2)``.
    This is the quantity the SWAP-test circuit estimates by sampling; it is used to verify the
    circuit kernel and for fast validation sweeps. It is also *efficiently classically computable*,
    which is why a simulator result with this encoding is not evidence of quantum advantage.
    """
    diff = np.asarray(a)[:, None, :] - np.asarray(b)[None, :, :]
    return np.prod(np.cos(diff / 2.0) ** 2, axis=2)


def _dist(values: np.ndarray) -> dict[str, float]:
    return {
        "min": float(values.min()),
        "p1": float(np.percentile(values, 1)),
        "p50": float(np.percentile(values, 50)),
        "p99": float(np.percentile(values, 99)),
        "max": float(values.max()),
        "mean": float(values.mean()),
        "std": float(values.std()),
    }
