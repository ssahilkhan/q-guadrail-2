"""Write ARTIFACT_MANIFEST.json with hashes, environment and source-integrity check."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXCLUDE = {"ARTIFACT_MANIFEST.json", "__pycache__"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception as exc:  # pragma: no cover - reported, not hidden
        return f"error: {exc}"


def write_run_manifest() -> None:
    """Merge E1/E2 into one run_manifest.json (the driver overwrote it per run)."""
    summary_path = HERE / "pipeline_experiments_summary.json"
    if not summary_path.exists():
        return
    import time

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    run_manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": git("rev-parse", "HEAD"),
        "worktree": str(ROOT),
        "experiment": "e1+e2",
        "k_folds": 5,
        "threshold": 0.5,
        "note": (
            "Merged from pipeline_experiments_summary.json. The per-experiment "
            "driver writes run_manifest.json once per experiment, so the last "
            "run (E2) overwrote E1; this merged view restores both."
        ),
        "e1": {
            "n_samples": 300,
            "elapsed_s": summary["e1"]["elapsed_s"],
            "qsvm_status_counts": summary["e1"]["qsvm_status_counts"],
            "fold_meta": summary["e1"]["fold_meta"],
            "metrics": summary["e1"]["metrics"],
            "category_metrics": summary["e1"]["category_metrics"],
        },
        "e2": {
            "n_samples": 540,
            "elapsed_s": summary["e2"]["elapsed_s"],
            "metrics_aggregate": summary["e2"]["metrics_aggregate"],
            "fold_metrics": summary["e2"]["fold_metrics"],
        },
    }
    (HERE / "run_manifest.json").write_text(
        json.dumps(run_manifest, indent=2), encoding="utf-8"
    )


def main() -> None:
    import numpy
    import sklearn

    write_run_manifest()

    files: dict[str, dict[str, object]] = {}
    for p in sorted(HERE.iterdir()):
        if p.is_file() and p.name not in EXCLUDE:
            files[p.name] = {"sha256": sha256(p), "bytes": p.stat().st_size}
    for sub in ["__pycache__"]:
        d = HERE / sub
        if d.is_dir():
            files[f"{sub}/"] = {"note": "excluded from run artifacts"}

    counts = {}
    for name in ["benchmark_10cat_meta.jsonl", "benchmark_binary_meta.jsonl"]:
        p = HERE / name
        if p.exists():
            labels: dict[str, int] = {}
            cats: dict[str, int] = {}
            with open(p, encoding="utf-8") as f:
                for line in f:
                    row = json.loads(line)
                    labels[str(row["label"])] = labels.get(str(row["label"]), 0) + 1
                    cats[row.get("category", "?")] = cats.get(row.get("category", "?"), 0) + 1
            counts[name] = {"rows": sum(labels.values()), "labels": labels, "categories": cats}

    manifest = {
        "run_id": "qexp_20261204_111357",
        "generated_by": "make_manifest.py",
        "commit": git("rev-parse", "HEAD"),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD") or "(detached)",
        "worktree": str(ROOT),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": {
            "numpy": numpy.__version__,
            "scikit-learn": sklearn.__version__,
        },
        "backend": "LocalSimulatorBackend (numpy statevector)",
        "qiskit_used": False,
        "hardware_used": False,
        "source_changes_outside_report_dir": git(
            "status", "--porcelain", "--", "src", "tests", "config", "pyproject.toml"
        )
        or "(none)",
        "datasets": counts,
        "configuration": {
            "k_folds_e1_e2_e5": 5,
            "quantum_shots": 128,
            "quantum_feature_count": 5,
            "quantum_cap": 40,
            "threshold": 0.5,
            "e3_maps": ["angle", "pauli", "zz", "amplitude"],
            "e4_sweeps": {
                "qubits": [3, 4, 5, 6],
                "shots": [128, 512, 1024],
                "cap": [20, 40, 80],
            },
            "e5_seeds": [42, 123, 456],
        },
        "files": files,
    }
    out = HERE / "ARTIFACT_MANIFEST.json"
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {out.name}: {len(files)} entries")


if __name__ == "__main__":
    main()
