"""Statistical analysis utilities for quantum-classical benchmarking."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats


@dataclass
class ConfidenceInterval:
    """Confidence interval for a metric."""
    mean: float
    std: float
    ci_lower: float
    ci_upper: float
    confidence_level: float = 0.95
    n_samples: int = 0

    def __str__(self) -> str:
        return f"{self.mean:.4f} ± {self.std:.4f} [{self.ci_lower:.4f}, {self.ci_upper:.4f}]"


def confidence_interval(
    mean: float,
    std: float,
    n: int,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Compute confidence interval using t-distribution."""
    if n <= 1:
        return (mean, mean)
    alpha = 1 - confidence
    t_val = stats.t.ppf(1 - alpha / 2, n - 1)
    margin = t_val * std / math.sqrt(n)
    return (mean - margin, mean + margin)


def mean_std_ci(values: list[float], confidence: float = 0.95) -> tuple[float, float, tuple[float, float]]:
    """Compute mean, std, and confidence interval."""
    if not values:
        return 0.0, 0.0, (0.0, 0.0)
    arr = np.array(values)
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    ci = confidence_interval(mean, std, len(arr), confidence)
    return mean, std, ci


def paired_ttest(
    vals_a: list[float],
    vals_b: list[float],
    alternative: str = "two-sided",
) -> dict:
    """Paired t-test between two sets of measurements."""
    if len(vals_a) != len(vals_b):
        raise ValueError("Arrays must have same length")
    if len(vals_a) < 2:
        return {"error": "Need at least 2 paired observations"}

    diffs = np.array(vals_a) - np.array(vals_b)
    n = len(diffs)
    mean_diff = float(np.mean(diffs))
    std_diff = float(np.std(diffs, ddof=1))

    if std_diff == 0:
        return {
            "t_statistic": float("inf") if mean_diff > 0 else float("-inf"),
            "p_value": 0.0 if mean_diff != 0 else 1.0,
            "mean_difference": mean_diff,
            "significant": mean_diff != 0,
        }

    t_stat = mean_diff / (std_diff / math.sqrt(len(diffs)))
    p_val = stats.t.sf(abs(t_stat), len(vals_a) - 1)
    if alternative == "two-sided":
        p_val *= 2
    elif alternative == "less":
        p_val = stats.t.cdf(t_stat, len(vals_a) - 1)
    elif alternative == "greater":
        p_val = stats.t.sf(t_stat, len(vals_a) - 1)

    return {
        "t_statistic": float(t_stat),
        "p_value": float(p_val),
        "mean_difference": mean_diff,
        "std_difference": float(np.std(diffs, ddof=1)),
        "significant": p_val < 0.05,
        "mean_a": float(np.mean(vals_a)),
        "mean_b": float(np.mean(vals_b)),
        "mean_difference": mean_diff,
    }


def welch_ttest(vals_a: list[float], vals_b: list[float]) -> dict:
    """Welch's t-test (unequal variances)."""
    a, b = np.array(vals_a), np.array(vals_b)
    n1, n2 = len(a), len(b)
    mean_a, mean_b = float(np.mean(a)), float(np.mean(b))
    var_a, var_b = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))

    if var_a == 0 and var_b == 0:
        return {"t_statistic": 0.0, "p_value": 1.0, "significant": False}

    t_stat = (mean_a - mean_b) / math.sqrt(var_a / n1 + var_b / n2)
    df = (var_a / n1 + var_b / n2) ** 2 / (
        (var_a / n1) ** 2 / (n1 - 1) + (var_b / n2) ** 2 / (n2 - 1)
    )
    p_val = 2 * stats.t.sf(abs(t_stat), df)
    return {
        "t_statistic": float(t_stat),
        "p_value": float(p_val),
        "significant": p_val < 0.05,
        "mean_a": mean_a,
        "mean_b": mean_b,
        "dof": float(df),
    }


def cohens_d(vals_a: list[float], vals_b: list[float]) -> float:
    """Cohen's d effect size."""
    a, b = np.array(vals_a), np.array(vals_b)
    n1, n2 = len(vals_a), len(vals_b)
    var_a, var_b = np.var(vals_a, ddof=1), np.var(vals_b, ddof=1)
    pooled_std = math.sqrt(((n1 - 1) * var_a + (n2 - 1) * var_b) / (n1 + n2 - 2))
    if pooled_std == 0:
        return 0.0
    return (np.mean(vals_a) - np.mean(vals_b)) / pooled_std


def benjamini_hochberg(p_values: list[float], alpha: float = 0.05) -> list[bool]:
    """Benjamini-Hochberg FDR correction."""
    sorted_p = sorted((p, i) for i, p in enumerate(p_values))
    m = len(p_values)
    results = [False] * m
    for i, (p_val, idx) in enumerate(sorted_p):
        if p_val <= alpha * (i + 1) / m:
            results[idx] = True
        else:
            break
    return results


def bootstrap_ci(
    data: list[float],
    statistic: callable = np.mean,
    n_bootstrap: int = 10000,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """Bootstrap confidence interval."""
    data = np.array(data)
    n = len(data)
    boot_stats = []
    for _ in range(n_bootstrap):
        sample = np.random.choice(data, size=n, replace=True)
        boot_stats.append(statistic(sample))
    alpha = 1 - confidence
    lower = np.percentile(boot_stats, 100 * alpha / 2)
    upper = np.percentile(boot_stats, 100 * (1 - alpha / 2))
    return float(lower), float(upper)


def mcnemar_test(y_true: np.ndarray, y_pred_a: np.ndarray, y_pred_b: np.ndarray) -> dict:
    """McNemar's test for comparing two classifiers on same data."""
    # Contingency table: [both correct, A only, B only, both wrong]
    both_correct = np.sum((y_pred_a == y_true) & (y_pred_b == y_true))
    a_only = np.sum((y_pred_a == y_true) & (y_pred_b != y_true))
    b_only = np.sum((y_pred_a != y_true) & (y_pred_b == y_true))
    both_wrong = np.sum((y_pred_a != y_true) & (y_pred_b != y_true))

    # McNemar's chi-squared
    if a_only + b_only == 0:
        return {"chi2": 0.0, "p_value": 1.0, "significant": False}
    chi2 = (abs(a_only - b_only) - 1) ** 2 / (a_only + b_only)
    p_val = 1 - stats.chi2.cdf(chi2, 1)
    return {
        "chi2": float(chi2),
        "p_value": float(p_val),
        "significant": p_val < 0.05,
        "discordant_a": int(a_only),
        "discordant_b": int(b_only),
    }


def friedman_test(*groups: list[float]) -> dict:
    """Friedman test for comparing multiple algorithms across multiple datasets."""
    k = len(groups)
    n = len(groups[0])
    if not all(len(g) == n for g in groups):
        raise ValueError("All groups must have same length")

    # Rank within each block (dataset)
    ranks = np.zeros((k, n))
    for i, group in enumerate(groups):
        ranks[i] = stats.rankdata(group)

    # Friedman statistic
    rank_sums = np.sum(ranks, axis=1)
    chi2 = 12 * n / (k * (k + 1)) * np.sum(rank_sums ** 2) - 3 * n * (k + 1)
    # Correction for ties would go here
    p_val = 1 - stats.chi2.cdf(chi2, k - 1)
    return {
        "chi2": float(chi2),
        "p_value": float(p_val),
        "significant": p_val < 0.05,
        "mean_ranks": {f"group_{i}": float(np.mean(ranks[i])) for i in range(k)},
    }


def nemenyi_posthoc(ranks: np.ndarray, alpha: float = 0.05) -> dict:
    """Nemenyi post-hoc test after Friedman test."""
    k, n = ranks.shape
    # Critical difference
    q_alpha = stats.studentized_range.ppf(1 - alpha, k, float("inf"))
    cd = q_alpha * math.sqrt(k * (k + 1) / (6 * n))

    pairs = []
    for i in range(k):
        for j in range(i + 1, k):
            diff = abs(np.mean(ranks[i]) - np.mean(ranks[j]))
            significant = diff > cd
            pairs.append({
                "group_i": i,
                "group_j": j,
                "rank_diff": abs(np.mean(ranks[i]) - np.mean(ranks[j])),
                "significant": significant,
            })
    return {
        "critical_difference": cd,
        "comparisons": pairs,
    }


__all__ = [
    "confidence_interval",
    "mean_std_ci",
    "paired_ttest",
    "welch_ttest",
    "cohens_d",
    "benjamini_hochberg",
    "bootstrap_ci",
    "mcnemar_test",
    "friedman_test",
    "nemenyi_posthoc",
]
