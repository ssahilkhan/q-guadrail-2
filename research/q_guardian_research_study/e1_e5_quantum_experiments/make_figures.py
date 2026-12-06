"""Dependency-free SVG figures for the quantum experiments.

matplotlib is not installed in the project venv, so this script writes plain
SVG with the standard library only. No application code is touched.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent

BG = "#0f1720"
FG = "#e6edf3"
GRID = "#2a3644"
COLORS = ["#4cc9f0", "#f72585", "#f8961e", "#90be6d", "#b5179e", "#577590", "#43aa8b"]


def esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def write_svg(path: Path, body: str, w: int = 980, h: int = 520) -> None:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}">\n'
        f'<rect width="{w}" height="{h}" fill="{BG}"/>\n{body}</svg>\n'
    )
    path.write_text(svg, encoding="utf-8")


def bar_chart(
    path: Path,
    title: str,
    groups: list[str],
    series: list[tuple[str, list[float | None]]],
    y_max: float = 1.0,
    y_label: str = "score",
) -> None:
    w, h = 1040, 560
    left, right, top, bottom = 70, 230, 70, 110
    plot_w, plot_h = w - left - right, h - top - bottom
    body = [f'<text x="{left}" y="34" fill="{FG}" font-family="Segoe UI,Arial" font-size="20" font-weight="600">{esc(title)}</text>']
    # grid + y ticks
    for i in range(6):
        y = top + plot_h * i / 5
        val = y_max * (5 - i) / 5
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(f'<text x="{left-10}" y="{y+5:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12" text-anchor="end">{val:.2f}</text>')
    body.append(f'<text x="20" y="{top+plot_h/2:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="13" transform="rotate(-90 20 {top+plot_h/2:.1f})" text-anchor="middle">{esc(y_label)}</text>')
    n_series = len(series)
    group_w = plot_w / max(1, len(groups))
    bar_w = min(46, (group_w * 0.8) / max(1, n_series))
    for gi, g in enumerate(groups):
        gx = left + gi * group_w
        body.append(f'<text x="{gx+group_w/2:.1f}" y="{h-bottom+28}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12" text-anchor="middle">{esc(g)}</text>')
        for si, (name, vals) in enumerate(series):
            v = vals[gi]
            if v is None:
                body.append(f'<text x="{gx+group_w/2+(si-(n_series-1)/2)*bar_w:.1f}" y="{h-bottom+46}" fill="#8b949e" font-family="Segoe UI,Arial" font-size="10" text-anchor="middle">n/a</text>')
                continue
            bh = max(0.0, min(1.0, v / y_max)) * plot_h
            x = gx + group_w / 2 + (si - (n_series - 1) / 2) * bar_w - bar_w / 2
            y = top + plot_h - bh
            body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w-3:.1f}" height="{bh:.1f}" fill="{COLORS[si % len(COLORS)]}" rx="2"/>')
            body.append(f'<text x="{x+bar_w/2:.1f}" y="{y-5:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="10" text-anchor="middle">{v:.3f}</text>')
    # legend
    lx, ly = w - right + 20, top + 10
    for si, (name, _) in enumerate(series):
        body.append(f'<rect x="{lx}" y="{ly+si*24}" width="14" height="14" fill="{COLORS[si % len(COLORS)]}" rx="2"/>')
        body.append(f'<text x="{lx+22}" y="{ly+si*24+12}" fill="{FG}" font-family="Segoe UI,Arial" font-size="13">{esc(name)}</text>')
    write_svg(path, "\n".join(body), w, h)


def line_chart(
    path: Path,
    title: str,
    x_labels: list[str],
    series: list[tuple[str, list[float]]],
    y_max: float = 1.0,
    y_label: str = "score",
) -> None:
    w, h = 1040, 360
    left, right, top, bottom = 70, 150, 56, 70
    plot_w, plot_h = w - left - right, h - top - bottom
    body = [f'<text x="{left}" y="30" fill="{FG}" font-family="Segoe UI,Arial" font-size="18" font-weight="600">{esc(title)}</text>']
    for i in range(5):
        y = top + plot_h * i / 4
        val = y_max * (4 - i) / 4
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(f'<text x="{left-10}" y="{y+5:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="11" text-anchor="end">{val:.2f}</text>')
    n = len(x_labels)
    for xi, lab in enumerate(x_labels):
        x = left + (plot_w * xi / max(1, n - 1))
        body.append(f'<text x="{x:.1f}" y="{h-bottom+24}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12" text-anchor="middle">{esc(lab)}</text>')
    for si, (name, vals) in enumerate(series):
        pts = []
        for xi, v in enumerate(vals):
            x = left + (plot_w * xi / max(1, n - 1))
            y = top + plot_h - max(0.0, min(1.0, v / y_max)) * plot_h
            pts.append(f"{x:.1f},{y:.1f}")
            body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{COLORS[si % len(COLORS)]}"/>')
        body.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{COLORS[si % len(COLORS)]}" stroke-width="2.5"/>')
        body.append(f'<rect x="{w-right+18}" y="{top+8+si*24}" width="12" height="12" fill="{COLORS[si % len(COLORS)]}" rx="2"/>')
        body.append(f'<text x="{w-right+36}" y="{top+19+si*24}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12">{esc(name)}</text>')
    body.append(f'<text x="20" y="{top+plot_h/2:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12" transform="rotate(-90 20 {top+plot_h/2:.1f})" text-anchor="middle">{esc(y_label)}</text>')
    write_svg(path, "\n".join(body), w, h)


def main() -> None:
    # Figure 1: model comparison (AUC) across E1, E2, E5
    p = json.loads((HERE / "pipeline_experiments_summary.json").read_text(encoding="utf-8"))
    models = ["hybrid_full", "hybrid_without_qsvm", "qsvm", "rule-engine", "isolation-forest", "random-forest", "xgboost"]
    e1 = [p["e1"]["metrics"].get(m, {}).get("roc_auc") for m in models]
    e2agg = {r["config"]: r for r in p["e2"]["metrics_aggregate"]}
    e2 = []
    for m in models:
        row = [r for r in p["e2"]["metrics_aggregate"] if r["config"] == m and r["metric"] == "roc_auc"]
        e2.append(row[0]["mean"] if row else None)
    e5 = []
    with open(HERE / "e5_multiseed_aggregate.csv", encoding="utf-8") as f:
        agg = {(r["config"], r["metric"]): r for r in csv.DictReader(f)}
    for m in models:
        e5.append(float(agg[(m, "roc_auc")]["mean"]) if (m, "roc_auc") in agg else None)
    short = ["hybrid+QSVM", "hybrid-QSVM", "QSVM only", "rule", "isolation forest", "random forest", "xgboost"]
    bar_chart(
        HERE / "fig1_model_auc.svg",
        "ROC-AUC by provider: 10-category (E1), balanced (E2), balanced 3-seed (E5)",
        short,
        [("E1 10-cat", e1), ("E2 balanced", e2), ("E5 3-seed", e5)],
        1.0,
        "ROC-AUC",
    )

    # Figure 2: feature maps
    with open(HERE / "e3_feature_maps.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by: dict[str, dict[str, str]] = defaultdict(dict)
    for r in rows:
        by[r["config"]][r["metric"]] = r["mean"]
    maps = ["angle", "pauli", "zz", "amplitude"]
    auc = [float(by[m]["roc_auc"]) if "roc_auc" in by[m] else None for m in maps]
    bal = [float(by[m]["balanced_accuracy"]) if "balanced_accuracy" in by[m] else None for m in maps]
    bar_chart(
        HERE / "fig2_feature_maps.svg",
        "E3 feature-map comparison (5 qubits, 128 shots, cap=40, 5-fold)",
        ["Angle (production)", "Pauli", "ZZ", "Amplitude"],
        [("ROC-AUC", auc), ("Balanced accuracy", bal)],
        1.0,
        "score",
    )

    # Figure 3: E4 scaling curves
    with open(HERE / "e4_scaling.csv", encoding="utf-8") as f:
        e4 = list(csv.DictReader(f))
    data: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for r in e4:
        if r.get("metric") in ("roc_auc", "matthews_corrcoef", "balanced_accuracy"):
            data[r["sweep"]][r["config"]][r["metric"]] = float(r["mean"])
    qubits = [data["qubits"][f"qubits={n}"] for n in [3, 4, 5, 6]]
    shots = [data["shots"][f"shots={s}"] for s in [128, 512, 1024]]
    caps = [data["cap"][f"cap={c}"] for c in [20, 40, 80]]

    w, h = 1040, 1080
    body = [f'<text x="70" y="34" fill="{FG}" font-family="Segoe UI,Arial" font-size="20" font-weight="600">E4 scaling (QSVM, angle map, balanced set)</text>']
    body.append(f'<text x="70" y="58" fill="#8b949e" font-family="Segoe UI,Arial" font-size="13">Top: qubits 3-6 | Middle: shots 128-1024 | Bottom: training cap 20-80</text>')
    panels = [
        ("Qubits / features", [str(n) for n in [3, 4, 5, 6]], qubits, 120),
        ("Shots", [str(s) for s in [128, 512, 1024]], shots, 440),
        ("Training cap (samples)", [str(c) for c in [20, 40, 80]], caps, 760),
    ]
    for title, labels, vals, oy in panels:
        left, right = 90, 760
        top, ph = oy, 230
        body.append(f'<text x="{left}" y="{top-8}" fill="{FG}" font-family="Segoe UI,Arial" font-size="14" font-weight="600">{esc(title)}</text>')
        for i in range(5):
            y = top + ph * i / 4
            body.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+(right-left)}" y2="{y:.1f}" stroke="{GRID}"/>')
            body.append(f'<text x="{left-8}" y="{y+4:.1f}" fill="{FG}" font-family="Segoe UI,Arial" font-size="10" text-anchor="end">{(4-i)/4:.2f}</text>')
        for metric, color, label in [("roc_auc", COLORS[0], "ROC-AUC"), ("balanced_accuracy", COLORS[1], "Balanced acc"), ("matthews_corrcoef", COLORS[2], "MCC")]:
            pts = []
            for xi, d in enumerate(vals):
                x = left + (right - left) * xi / max(1, len(vals) - 1)
                v = d.get(metric, 0.0)
                y = top + ph - v * ph
                pts.append(f"{x:.1f},{y:.1f}")
                body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{color}"/>')
                body.append(f'<text x="{x:.1f}" y="{y-7:.1f}" fill="{color}" font-family="Segoe UI,Arial" font-size="10" text-anchor="middle">{v:.2f}</text>')
            body.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="2.2"/>')
        for xi, lab in enumerate(labels):
            x = left + (right - left) * xi / max(1, len(labels) - 1)
            body.append(f'<text x="{x:.1f}" y="{top+ph+20}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12" text-anchor="middle">{esc(lab)}</text>')
        for si, (metric, color, label) in enumerate([("roc_auc", COLORS[0], "ROC-AUC"), ("balanced_accuracy", COLORS[1], "Balanced acc"), ("matthews_corrcoef", COLORS[2], "MCC")]):
            body.append(f'<rect x="800" y="{oy+8+si*22}" width="12" height="12" fill="{color}" rx="2"/>')
            body.append(f'<text x="818" y="{oy+19+si*22}" fill="{FG}" font-family="Segoe UI,Arial" font-size="12">{label}</text>')
    write_svg(HERE / "fig3_scaling.svg", "\n".join(body), w, h)
    print("figures written")


if __name__ == "__main__":
    main()
